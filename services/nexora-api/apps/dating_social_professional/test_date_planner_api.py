from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .models import DatingDatePlan, DatingMatch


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
