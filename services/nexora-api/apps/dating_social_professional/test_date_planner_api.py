from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch

from django.db import close_old_connections, connection
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.identity.models import NexoraUser
from .date_reminders import schedule_date_plan_reminders
from .date_reminder_worker import process_due_date_plan_reminders
from .models import (
    DatingBlock,
    DatingDatePlan,
    DatingConversation,
    DatingConversationPresenceSession,
    DatingDatePlanReminder,
    DatingMatch,
    DatingNotification,
    DatingNotificationPreference,
    DatingPushDeliveryOutbox,
    DatingPushToken,
)
from .notifications.ports import PushDeliveryResult
from .notifications.worker import process_due_push_deliveries


class DatingDatePlanApiTests(APITestCase):
    def setUp(self):
        self.organizer = NexoraUser.objects.create(
            email="date-organizer@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.partner = NexoraUser.objects.create(
            email="date-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.unrelated = NexoraUser.objects.create(
            email="date-unrelated@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.match = DatingMatch.objects.create(
            user_a=self.organizer,
            user_b=self.partner,
        )
        self.client.force_authenticate(user=self.organizer)
        self.collection_url = "/api/v1/dating/date-plans/"

    def payload(self, **overrides):
        values = {
            "match": str(self.match.id),
            "activity": DatingDatePlan.Activity.COFFEE,
            "title": "Coffee together",
            "starts_at": (timezone.now() + timedelta(days=3)).isoformat(),
            "timezone_name": "Asia/Makassar",
            "location_name": "Public coffee shop",
            "notes": "Meet near the entrance.",
        }
        values.update(overrides)
        return values

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_match_partner_can_accept_a_proposed_date(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["status"], DatingDatePlan.Status.PROPOSED)
        self.assertEqual(created.data["organizer_id"], str(self.organizer.id))
        self.assertFalse(created.data["can_respond"])
        dispatch.assert_called_once()

        self.client.force_authenticate(user=self.partner)
        with patch(
            "apps.dating_social_professional.date_planner_api."
            "schedule_date_plan_reminders"
        ) as schedule:
            response = self.client.post(
                f"{self.collection_url}{created.data['id']}/response/",
                {"decision": "accept"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], DatingDatePlan.Status.ACCEPTED)
        schedule.assert_called_once()

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_invitation_response_is_single_use(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        accepted = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )
        stale_decline = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "decline"},
            format="json",
        )

        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(stale_decline.status_code, 409)
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        self.assertEqual(plan.status, DatingDatePlan.Status.ACCEPTED)
        self.assertEqual(
            DatingDatePlanReminder.objects.filter(date_plan=plan).count(), 4
        )
        self.assertEqual(dispatch.call_count, 2)

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_organizer_cannot_accept_own_invitation(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        response = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            DatingDatePlan.objects.get(pk=created.data["id"]).status,
            DatingDatePlan.Status.PROPOSED,
        )

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_unrelated_account_cannot_read_or_respond_to_plan(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.unrelated)
        listed = self.client.get(self.collection_url)
        response = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["items"], [])
        self.assertEqual(response.status_code, 404)

    def test_past_date_plan_is_rejected(self):
        response = self.client.post(
            self.collection_url,
            self.payload(starts_at=(timezone.now() - timedelta(days=1)).isoformat()),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("starts_at", response.data)

    def test_date_plan_requires_an_active_mutual_match(self):
        self.match.active = False
        self.match.save(update_fields=("active", "updated_at"))

        response = self.client.post(
            self.collection_url, self.payload(), format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("match", response.data)


    def test_duplicate_pending_invitation_for_same_match_is_rejected(self):
        with patch(
            "apps.dating_social_professional.date_planner_api."
            "DatingNotificationService.create_and_dispatch"
        ) as dispatch:
            first = self.client.post(
                self.collection_url, self.payload(), format="json"
            )
            second = self.client.post(
                self.collection_url,
                self.payload(
                    starts_at=(timezone.now() + timedelta(days=4)).isoformat()
                ),
                format="json",
            )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertIn("already awaiting a response", second.data["detail"])
        self.assertEqual(
            DatingDatePlan.objects.filter(
                match=self.match,
                status=DatingDatePlan.Status.PROPOSED,
            ).count(),
            1,
        )
        dispatch.assert_called_once()

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_new_invitation_is_allowed_after_previous_invitation_is_declined(
        self, dispatch
    ):
        first = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(first.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        declined = self.client.post(
            f"{self.collection_url}{first.data['id']}/response/",
            {"decision": "decline"},
            format="json",
        )
        self.assertEqual(declined.status_code, 200)
        self.assertEqual(declined.data["status"], DatingDatePlan.Status.DECLINED)

        self.client.force_authenticate(user=self.organizer)
        second = self.client.post(
            self.collection_url,
            self.payload(
                starts_at=(timezone.now() + timedelta(days=4)).isoformat()
            ),
            format="json",
        )

        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["status"], DatingDatePlan.Status.PROPOSED)
        self.assertEqual(
            DatingDatePlan.objects.filter(match=self.match).count(), 2
        )
        self.assertEqual(dispatch.call_count, 3)


    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_acceptance_schedules_two_reminders_for_both_participants(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        response = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        reminders = DatingDatePlanReminder.objects.filter(date_plan=plan)

        self.assertEqual(plan.reminder_version, 1)
        self.assertEqual(reminders.count(), 4)
        self.assertSetEqual(
            set(reminders.values_list("recipient_id", flat=True)),
            {self.organizer.id, self.partner.id},
        )
        self.assertSetEqual(
            set(reminders.values_list("status", flat=True)),
            {DatingDatePlanReminder.Status.PENDING},
        )

        self.client.force_authenticate(user=self.organizer)
        cancelled = self.client.post(
            f"{self.collection_url}{plan.id}/lifecycle/",
            {"action": "cancel"},
            format="json",
        )

        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["status"], DatingDatePlan.Status.CANCELLED)
        self.assertSetEqual(
            set(reminders.values_list("status", flat=True)),
            {DatingDatePlanReminder.Status.CANCELLED},
        )

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    @patch(
        "apps.dating_social_professional.date_planner_api."
        "schedule_date_plan_reminders"
    )
    def test_reschedule_requires_partner_approval_and_replaces_schedule(
        self, schedule, dispatch
    ):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        accepted = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)

        self.client.force_authenticate(user=self.organizer)
        proposed_start = timezone.now() + timedelta(days=5)
        proposed = self.client.post(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {
                "starts_at": proposed_start.isoformat(),
                "timezone_name": "Asia/Makassar",
                "location_name": "New public venue",
                "notes": "Meet at the main entrance.",
            },
            format="json",
        )

        self.assertEqual(proposed.status_code, 200)
        self.assertEqual(
            proposed.data["reschedule"]["location_name"], "New public venue"
        )

        self_response = self.client.put(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(self_response.status_code, 409)

        self.client.force_authenticate(user=self.partner)
        partner_response = self.client.put(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(partner_response.status_code, 200)
        self.assertEqual(
            partner_response.data["location_name"], "New public venue"
        )
        self.assertEqual(
            partner_response.data["starts_at"],
            proposed_start.isoformat(),
        )
        self.assertIsNone(partner_response.data["reschedule"])
        self.assertEqual(schedule.call_count, 2)


    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    @patch(
        "apps.dating_social_professional.date_planner_api."
        "schedule_date_plan_reminders"
    )
    def test_reschedule_proposal_cannot_be_overwritten_or_replayed(
        self, schedule, dispatch
    ):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        accepted = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)

        self.client.force_authenticate(user=self.organizer)
        first_proposal = self.client.post(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {
                "starts_at": (timezone.now() + timedelta(days=6)).isoformat(),
                "timezone_name": "Asia/Makassar",
                "location_name": "First proposed venue",
                "notes": "",
            },
            format="json",
        )
        overwritten_proposal = self.client.post(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {
                "starts_at": (timezone.now() + timedelta(days=7)).isoformat(),
                "timezone_name": "Asia/Makassar",
                "location_name": "Second proposed venue",
                "notes": "",
            },
            format="json",
        )
        self.assertEqual(first_proposal.status_code, 200)
        self.assertEqual(overwritten_proposal.status_code, 409)

        self.client.force_authenticate(user=self.partner)
        accepted_proposal = self.client.put(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {"decision": "accept"},
            format="json",
        )
        replayed_response = self.client.put(
            f"{self.collection_url}{created.data['id']}/reschedule/",
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(accepted_proposal.status_code, 200)
        self.assertEqual(replayed_response.status_code, 409)
        self.assertEqual(
            accepted_proposal.data["location_name"], "First proposed venue"
        )
        self.assertEqual(schedule.call_count, 2)
        self.assertEqual(dispatch.call_count, 4)


    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_completing_a_date_cancels_remaining_reminders(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        plan.status = DatingDatePlan.Status.ACCEPTED
        plan.starts_at = timezone.now() - timedelta(minutes=30)
        plan.save(update_fields=("status", "starts_at", "updated_at"))

        reminder = DatingDatePlanReminder.objects.create(
            date_plan=plan,
            recipient=self.organizer,
            reminder_type=DatingDatePlanReminder.ReminderType.ONE_HOUR,
            schedule_version=plan.reminder_version,
            scheduled_for=timezone.now() - timedelta(minutes=10),
        )

        response = self.client.post(
            f"{self.collection_url}{plan.id}/lifecycle/",
            {"action": "complete"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], DatingDatePlan.Status.COMPLETED)
        reminder.refresh_from_db()
        self.assertEqual(
            reminder.status, DatingDatePlanReminder.Status.CANCELLED
        )

    def test_invalid_iana_timezone_is_rejected(self):
        response = self.client.post(
            self.collection_url,
            self.payload(timezone_name="Mars/Olympus"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("timezone_name", response.data)
        self.assertFalse(DatingDatePlan.objects.exists())

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_declining_an_invitation_does_not_schedule_reminders(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        response = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "decline"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], DatingDatePlan.Status.DECLINED)
        self.assertFalse(
            DatingDatePlanReminder.objects.filter(
                date_plan_id=created.data["id"]
            ).exists()
        )
        self.assertEqual(dispatch.call_count, 2)



    def test_rescheduling_replaces_all_pending_reminders_with_new_version(self):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.partner)
        accepted = self.client.post(
            f"{self.collection_url}{created.data['id']}/response/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)

        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        first_version = list(
            DatingDatePlanReminder.objects.filter(date_plan=plan).order_by("id")
        )
        self.assertEqual(len(first_version), 4)
        self.assertEqual({item.schedule_version for item in first_version}, {1})

        plan.starts_at = timezone.now() + timedelta(days=6)
        plan.save(update_fields=("starts_at", "updated_at"))
        created_count = schedule_date_plan_reminders(plan)

        self.assertEqual(created_count, 4)
        plan.refresh_from_db()
        self.assertEqual(plan.reminder_version, 2)

        for reminder in first_version:
            reminder.refresh_from_db()
            self.assertEqual(
                reminder.status, DatingDatePlanReminder.Status.CANCELLED
            )

        replacement = DatingDatePlanReminder.objects.filter(
            date_plan=plan,
            schedule_version=2,
        )
        self.assertEqual(replacement.count(), 4)
        self.assertSetEqual(
            set(replacement.values_list("status", flat=True)),
            {DatingDatePlanReminder.Status.PENDING},
        )
        self.assertEqual(
            set(replacement.values_list("recipient_id", flat=True)),
            {self.organizer.id, self.partner.id},
        )

    @patch(
        "apps.dating_social_professional.date_reminder_worker."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_reminder_worker_discards_obsolete_schedule_versions(self, dispatch):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)
        dispatch.reset_mock()
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        plan.status = DatingDatePlan.Status.ACCEPTED
        plan.save(update_fields=("status", "updated_at"))
        schedule_date_plan_reminders(plan)

        DatingDatePlanReminder.objects.filter(date_plan=plan).update(
            schedule_version=0,
            available_at=timezone.now(),
        )
        processed = process_due_date_plan_reminders(limit=4)

        self.assertEqual(processed, 4)
        self.assertSetEqual(
            set(
                DatingDatePlanReminder.objects.filter(date_plan=plan).values_list(
                    "status", flat=True
                )
            ),
            {DatingDatePlanReminder.Status.CANCELLED},
        )
        dispatch.assert_not_called()


    @patch(
        "apps.dating_social_professional.date_reminder_worker."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_reminder_worker_retries_then_marks_exhausted_delivery_failed(
        self, dispatch
    ):
        created = self.client.post(
            self.collection_url, self.payload(), format="json"
        )
        self.assertEqual(created.status_code, 201)
        dispatch.reset_mock()
        dispatch.side_effect = RuntimeError("temporary notification store failure")
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        plan.status = DatingDatePlan.Status.ACCEPTED
        plan.save(update_fields=("status", "updated_at"))
        schedule_date_plan_reminders(plan)
        reminder = DatingDatePlanReminder.objects.filter(date_plan=plan).first()
        DatingDatePlanReminder.objects.filter(pk=reminder.pk).update(
            available_at=timezone.now()
        )

        processed = process_due_date_plan_reminders(limit=1, max_attempts=2)
        self.assertEqual(processed, 1)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, DatingDatePlanReminder.Status.PENDING)
        self.assertEqual(reminder.attempts, 1)
        self.assertIn("temporary notification store failure", reminder.last_error)
        self.assertGreater(reminder.available_at, timezone.now())

        DatingDatePlanReminder.objects.filter(pk=reminder.pk).update(
            available_at=timezone.now()
        )
        processed = process_due_date_plan_reminders(limit=1, max_attempts=2)
        self.assertEqual(processed, 1)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, DatingDatePlanReminder.Status.FAILED)
        self.assertEqual(reminder.attempts, 2)
        self.assertEqual(dispatch.call_count, 2)


    @patch(
        "apps.dating_social_professional.date_reminder_worker."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_successfully_sent_reminder_is_not_dispatched_twice(self, dispatch):
        with patch(
            "apps.dating_social_professional.date_planner_api."
            "DatingNotificationService.create_and_dispatch"
        ):
            created = self.client.post(
                self.collection_url, self.payload(), format="json"
            )
        self.assertEqual(created.status_code, 201)
        plan = DatingDatePlan.objects.get(pk=created.data["id"])
        plan.status = DatingDatePlan.Status.ACCEPTED
        plan.save(update_fields=("status", "updated_at"))
        schedule_date_plan_reminders(plan)
        reminder = DatingDatePlanReminder.objects.filter(date_plan=plan).first()
        DatingDatePlanReminder.objects.filter(pk=reminder.pk).update(
            available_at=timezone.now()
        )

        self.assertEqual(process_due_date_plan_reminders(limit=1), 1)
        self.assertEqual(process_due_date_plan_reminders(limit=1), 0)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, DatingDatePlanReminder.Status.SENT)
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual(
            dispatch.call_args.kwargs["data"]["date_plan_reminder_id"],
            str(reminder.id),
        )

    @patch(
        "apps.dating_social_professional.notifications.service."
        "DatingNotificationService._run_outbox",
        side_effect=RuntimeError("push provider unavailable"),
    )
    def test_push_dispatch_failure_does_not_fail_committed_notification(
        self, run_outbox
    ):
        from .notifications.service import DatingNotificationService
        from .models import DatingNotification

        token = DatingPushToken.objects.create(
            user=self.partner,
            token="ExponentPushToken[date-plan-commit-test]",
            platform="android",
        )
        with self.captureOnCommitCallbacks(execute=True):
            notification = DatingNotificationService.create_and_dispatch(
                recipient_id=self.partner.id,
                notification_type="date_plan",
                title="Upcoming date",
                body="Your date starts soon.",
                data={
                    "event": "date_plan_reminder",
                    "date_plan_reminder_id": "test-id",
                },
            )

        self.assertTrue(
            DatingNotification.objects.filter(pk=notification.pk).exists()
        )
        self.assertTrue(
            DatingPushDeliveryOutbox.objects.filter(
                notification=notification,
                push_token=token,
                status=DatingPushDeliveryOutbox.Status.PENDING,
            ).exists()
        )
        run_outbox.assert_called_once_with(limit=1)


class DatingDatePlanConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.organizer = NexoraUser.objects.create(
            email="date-concurrency-organizer@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.partner = NexoraUser.objects.create(
            email="date-concurrency-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.match = DatingMatch.objects.create(
            user_a=self.organizer,
            user_b=self.partner,
        )
        self.collection_url = "/api/v1/dating/date-plans/"

    def payload(self):
        return {
            "match": str(self.match.id),
            "activity": DatingDatePlan.Activity.COFFEE,
            "title": "Concurrent coffee invitation",
            "starts_at": (timezone.now() + timedelta(days=3)).isoformat(),
            "timezone_name": "Asia/Makassar",
            "location_name": "Public coffee shop",
            "notes": "",
        }

    def _post_invitation(self, barrier):
        close_old_connections()
        try:
            client = APIClient()
            client.force_authenticate(user=self.organizer)
            barrier.wait(timeout=10)
            response = client.post(
                self.collection_url,
                self.payload(),
                format="json",
            )
            return response.status_code
        finally:
            close_old_connections()

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_concurrent_invitations_for_same_match_create_only_one_plan(
        self, dispatch
    ):
        if connection.vendor != "postgresql":
            self.skipTest("This test verifies PostgreSQL SELECT FOR UPDATE semantics.")

        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(self._post_invitation, barrier)
                for _ in range(2)
            ]
            response_statuses = sorted(future.result(timeout=30) for future in futures)

        self.assertEqual(response_statuses, [201, 409])
        self.assertEqual(
            DatingDatePlan.objects.filter(
                match=self.match,
                status=DatingDatePlan.Status.PROPOSED,
            ).count(),
            1,
        )
        dispatch.assert_called_once()

class DatingPushOutboxTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="push-outbox@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.DATE_PLAN,
            title="Upcoming date",
            body="Your date starts soon.",
            data={"event": "date_plan_reminder"},
        )
        self.token = DatingPushToken.objects.create(
            user=self.user,
            token="ExponentPushToken[outbox-test]",
            platform="android",
        )
        self.delivery = DatingPushDeliveryOutbox.objects.create(
            notification=self.notification,
            push_token=self.token,
            available_at=timezone.now(),
        )

    @patch(
        "apps.dating_social_professional.notifications.worker."
        "process_due_push_deliveries"
    )
    def test_notification_dispatch_persists_outbox_before_worker_run(self, worker):
        from .notifications.service import DatingNotificationService

        self.delivery.delete()
        with self.captureOnCommitCallbacks(execute=True):
            DatingNotificationService.dispatch(
                notification_id=self.notification.id
            )

        self.assertTrue(
            DatingPushDeliveryOutbox.objects.filter(
                notification=self.notification,
                push_token=self.token,
                status=DatingPushDeliveryOutbox.Status.PENDING,
            ).exists()
        )
        worker.assert_called_once_with(limit=1)

    def test_notification_and_outbox_roll_back_together(self):
        from django.db import transaction

        from .notifications.service import DatingNotificationService

        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                DatingNotificationService.create_and_dispatch(
                    recipient_id=self.user.id,
                    notification_type="date_plan",
                    title="Rollback notification",
                    body="This must not persist.",
                )
                raise RuntimeError("force rollback")

        self.assertFalse(
            DatingNotification.objects.filter(
                recipient=self.user,
                title="Rollback notification",
            ).exists()
        )
        self.assertFalse(
            DatingPushDeliveryOutbox.objects.filter(
                notification__recipient=self.user,
                notification__title="Rollback notification",
            ).exists()
        )

    def test_provider_acceptance_marks_outbox_delivery_sent(self):
        class AcceptedProvider:
            def send(self, messages):
                self.messages = messages
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=True,
                    )
                ]

        provider = AcceptedProvider()
        processed = process_due_push_deliveries(limit=1, provider=provider)

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.SENT,
        )
        self.assertEqual(self.delivery.attempts, 1)
        self.assertIsNotNone(self.delivery.sent_at)
        self.assertEqual(len(provider.messages), 1)
        self.assertEqual(
            provider.messages[0].data["deliveryId"],
            str(self.delivery.id),
        )

    def test_provider_failure_is_persisted_for_later_retry(self):
        class UnavailableProvider:
            def send(self, messages):
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=False,
                    )
                ]

        processed = process_due_push_deliveries(
            limit=1,
            max_attempts=3,
            provider=UnavailableProvider(),
        )

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.PENDING,
        )
        self.assertEqual(self.delivery.attempts, 1)
        self.assertGreater(self.delivery.available_at, timezone.now())
        self.assertTrue(self.delivery.last_error)

    def test_delivery_becomes_failed_after_retry_budget_is_exhausted(self):
        class UnavailableProvider:
            def send(self, messages):
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=False,
                    )
                ]

        processed = process_due_push_deliveries(
            limit=1,
            max_attempts=1,
            provider=UnavailableProvider(),
        )

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.FAILED,
        )
        self.assertEqual(self.delivery.attempts, 1)

    def test_queued_delivery_is_cancelled_after_push_consent_is_revoked(self):
        DatingNotificationPreference.objects.create(
            user=self.user,
            push_enabled=False,
        )

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError("A revoked push preference must prevent delivery.")

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(self.delivery.attempts, 1)

    def test_queued_date_plan_push_is_cancelled_after_category_consent_is_revoked(self):
        DatingNotificationPreference.objects.create(
            user=self.user,
            date_plan_push_enabled=False,
        )

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError(
                    "Revoking date-plan reminders must prevent queued delivery."
                )

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(self.delivery.attempts, 1)

    def test_queued_date_plan_push_is_cancelled_after_plan_is_cancelled(self):
        partner = NexoraUser.objects.create(
            email="push-date-plan-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=partner)
        plan = DatingDatePlan.objects.create(
            organizer=partner,
            match=match,
            activity=DatingDatePlan.Activity.COFFEE,
            title="Coffee together",
            starts_at=timezone.now() + timedelta(days=2),
            timezone_name="Asia/Makassar",
            location_name="Public coffee shop",
            status=DatingDatePlan.Status.ACCEPTED,
        )
        self.delivery.delete()
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.DATE_PLAN,
            title="Upcoming date",
            body="Your date starts soon.",
            data={"date_plan_id": str(plan.id), "event": "date_plan_reminder"},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )
        plan.status = DatingDatePlan.Status.CANCELLED
        plan.save(update_fields=("status", "updated_at"))

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError(
                    "A cancelled date plan must not trigger a reminder push."
                )

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(
            delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(delivery.attempts, 1)


    def test_queued_date_plan_push_is_cancelled_after_plan_is_completed(self):
        partner = NexoraUser.objects.create(
            email="push-completed-date-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=partner)
        plan = DatingDatePlan.objects.create(
            organizer=partner,
            match=match,
            activity=DatingDatePlan.Activity.COFFEE,
            title="Coffee together",
            starts_at=timezone.now() - timedelta(hours=2),
            timezone_name="Asia/Makassar",
            location_name="Public coffee shop",
            status=DatingDatePlan.Status.COMPLETED,
            completed_at=timezone.now(),
        )
        self.delivery.delete()
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.DATE_PLAN,
            title="Upcoming date",
            body="Your date starts soon.",
            data={"date_plan_id": str(plan.id), "event": "date_plan_reminder"},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError(
                    "A completed date plan must not trigger a reminder push."
                )

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(
            delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(delivery.attempts, 1)

    def test_queued_match_push_is_cancelled_after_match_becomes_inactive(self):
        self.delivery.delete()
        partner = NexoraUser.objects.create(
            email="push-match-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(
            user_a=self.user,
            user_b=partner,
        )
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.MATCH,
            title="New match",
            body="You have a new match.",
            data={"match_id": str(match.id)},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )
        match.active = False
        match.save(update_fields=("active", "updated_at"))

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError("An inactive match must not trigger a push.")

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(
            delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(delivery.attempts, 1)

    def test_message_push_is_cancelled_while_recipient_is_active_in_conversation(self):
        partner = NexoraUser.objects.create(
            email="push-presence-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=partner)
        conversation = DatingConversation.objects.create(match=match)
        self.delivery.delete()
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.MESSAGE,
            title="New message",
            body="You received a message.",
            data={"conversation_id": str(conversation.id)},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )
        DatingConversationPresenceSession.objects.create(
            user=self.user,
            session_id=uuid4(),
            conversation=conversation,
            active=True,
            last_seen_at=timezone.now(),
        )

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError(
                    "An active conversation must suppress message push delivery."
                )

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(
            delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(delivery.attempts, 1)

    def test_message_push_is_cancelled_after_a_mutual_block_is_created(self):
        partner = NexoraUser.objects.create(
            email="push-block-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=partner)
        conversation = DatingConversation.objects.create(match=match)
        self.delivery.delete()
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.MESSAGE,
            title="New message",
            body="You received a message.",
            data={"conversation_id": str(conversation.id)},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )
        DatingBlock.objects.create(blocker=partner, blocked=self.user)

        class MustNotSendProvider:
            def send(self, messages):
                raise AssertionError("A blocked match must not trigger a message push.")

        processed = process_due_push_deliveries(
            limit=1,
            provider=MustNotSendProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(
            delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertEqual(delivery.attempts, 1)

    def test_message_push_is_allowed_after_presence_becomes_stale(self):
        partner = NexoraUser.objects.create(
            email="push-stale-presence-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=partner)
        conversation = DatingConversation.objects.create(match=match)
        self.delivery.delete()
        notification = DatingNotification.objects.create(
            recipient=self.user,
            type=DatingNotification.Type.MESSAGE,
            title="New message",
            body="You received a message.",
            data={"conversation_id": str(conversation.id)},
        )
        delivery = DatingPushDeliveryOutbox.objects.create(
            notification=notification,
            push_token=self.token,
            available_at=timezone.now(),
        )
        DatingConversationPresenceSession.objects.create(
            user=self.user,
            session_id=uuid4(),
            conversation=conversation,
            active=True,
            last_seen_at=timezone.now() - timedelta(seconds=61),
        )

        class AcceptedProvider:
            def send(self, messages):
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=True,
                    )
                ]

        processed = process_due_push_deliveries(
            limit=1,
            provider=AcceptedProvider(),
        )

        self.assertEqual(processed, 1)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, DatingPushDeliveryOutbox.Status.SENT)
        self.assertEqual(delivery.attempts, 1)

    def test_stale_processing_delivery_is_reclaimed(self):
        self.delivery.status = DatingPushDeliveryOutbox.Status.PROCESSING
        self.delivery.locked_at = timezone.now() - timedelta(minutes=6)
        self.delivery.save(update_fields=("status", "locked_at", "updated_at"))

        class AcceptedProvider:
            def send(self, messages):
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=True,
                    )
                ]

        processed = process_due_push_deliveries(
            limit=1,
            provider=AcceptedProvider(),
        )

        self.assertEqual(processed, 1)
        self.delivery.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.SENT,
        )
        self.assertEqual(self.delivery.attempts, 1)

    def test_invalid_expo_token_is_deactivated(self):
        class InvalidTokenProvider:
            def send(self, messages):
                return [
                    PushDeliveryResult(
                        token=messages[0].token,
                        accepted=False,
                        invalid_token=True,
                    )
                ]

        process_due_push_deliveries(
            limit=1,
            provider=InvalidTokenProvider(),
        )
        self.delivery.refresh_from_db()
        self.token.refresh_from_db()
        self.assertEqual(
            self.delivery.status,
            DatingPushDeliveryOutbox.Status.CANCELLED,
        )
        self.assertFalse(self.token.active)

