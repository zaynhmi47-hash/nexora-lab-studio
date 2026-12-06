from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
from apps.control_plane.models import ControlPlanePrincipal, ControlPlaneRole
from apps.dating_social_professional.models import (
    DatingConversation,
    DatingConversationPresence,
    DatingDatePlan,
    DatingDatePlanReminder,
    DatingDevicePresence,
    DatingMatch,
    DatingProfile,
)
from apps.identity.models import (
    IdentityBirthDateCorrectionRequest,
    IdentityProviderAccount,
    NexoraUser,
)


class IdentityBirthDateGovernanceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="birthdate-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
            birth_date=date(1995, 1, 1),
            birth_date_source="legacy_import",
            birth_date_recorded_at=timezone.now(),
        )
        self.provider = IdentityProviderAccount.objects.create(
            user=self.user,
            provider="firebase",
            provider_subject="firebase-subject-1",
            claims={"auth_time": int(timezone.now().timestamp())},
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_user_can_read_only_their_birth_date_and_verification_state(self):
        response = self.client.get("/api/v1/identity/birth-date/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["birth_date"], "1995-01-01")
        self.assertFalse(response.data["verified"])
        self.assertIsNone(response.data["pending_correction"])
        self.assertIsNone(response.data["latest_correction"])

    def test_correction_request_requires_recent_reauthentication(self):
        self.provider.claims = {"auth_time": int((timezone.now() - timedelta(hours=1)).timestamp())}
        self.provider.save(update_fields=["claims", "updated_at"])

        response = self.client.post(
            "/api/v1/identity/birth-date/",
            {"requested_birth_date": "1994-02-03", "reason": "My original birth date was entered incorrectly."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_user_can_submit_one_correction_request(self):
        response = self.client.post(
            "/api/v1/identity/birth-date/",
            {"requested_birth_date": "1994-02-03", "reason": "My original birth date was entered incorrectly."},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(
            IdentityBirthDateCorrectionRequest.objects.filter(user=self.user).count(), 1
        )
        audit = ControlPlaneAuditEvent.objects.get(
            event_type=ControlPlaneAuditEventType.BIRTH_DATE_CORRECTION_SUBMITTED,
        )
        self.assertEqual(audit.actor_id, self.user.id)
        self.assertEqual(audit.target_id, self.user.id)
        self.assertEqual(audit.metadata, {"request_id": response.data["id"]})

    def test_duplicate_pending_correction_is_rejected(self):
        IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date(1994, 2, 3),
            reason="First correction request with sufficient details.",
        )

        response = self.client.post(
            "/api/v1/identity/birth-date/",
            {"requested_birth_date": "1993-03-04", "reason": "Second correction request with sufficient details."},
            format="json",
        )

        self.assertEqual(response.status_code, 409)

    def test_approved_correction_updates_identity_and_dating_mirror(self):
        profile = DatingProfile.objects.create(
            user=self.user,
            display_name="Birth Date Owner",
            birth_date=self.user.birth_date,
        )
        correction = IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date(1994, 2, 3),
            reason="My original birth date was entered incorrectly.",
        )
        reviewer = NexoraUser.objects.create(
            email="security-reviewer@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        ControlPlanePrincipal.objects.create(
            user=reviewer,
            role=ControlPlaneRole.SECURITY_ADMIN,
            enabled=True,
        )
        session = self.client.session
        session["control_plane_user_id"] = str(reviewer.id)
        session.save()

        response = self.client.post(
            f"/ops/identity/birth-date-corrections/{correction.id}/",
            {"decision": "approve", "review_note": "Reviewed supporting evidence."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        profile.refresh_from_db()
        correction.refresh_from_db()
        self.assertEqual(self.user.birth_date, date(1994, 2, 3))
        self.assertEqual(self.user.birth_date_source, "reviewed_correction")
        self.assertIsNone(self.user.birth_date_verified_at)
        self.assertEqual(profile.birth_date, date(1994, 2, 3))
        self.assertEqual(correction.status, IdentityBirthDateCorrectionRequest.Status.APPROVED)
        self.assertEqual(correction.reviewer_id, reviewer.id)
        audit = ControlPlaneAuditEvent.objects.get(
            event_type=ControlPlaneAuditEventType.BIRTH_DATE_CORRECTION_REVIEWED,
            target=self.user,
        )
        self.assertEqual(audit.actor_id, reviewer.id)
        self.assertEqual(audit.metadata["decision"], "approve")
        owner_status = self.client.get("/api/v1/identity/birth-date/")
        self.assertEqual(owner_status.data["latest_correction"]["status"], "approved")
        self.assertIsNotNone(owner_status.data["latest_correction"]["reviewed_at"])

    def test_approved_correction_to_minor_disables_day_date_discovery(self):
        profile = DatingProfile.objects.create(
            user=self.user,
            display_name="Birth Date Owner",
            birth_date=self.user.birth_date,
            discovery_enabled=True,
        )
        counterpart = NexoraUser.objects.create(
            email="dating-counterpart@example.test",
            status=NexoraUser.Status.ACTIVE,
            birth_date=date(1990, 1, 1),
        )
        match = DatingMatch.objects.create(user_a=self.user, user_b=counterpart)
        conversation = DatingConversation.objects.create(match=match)
        date_plan = DatingDatePlan.objects.create(
            match=match,
            organizer=self.user,
            title="Coffee date",
            starts_at=timezone.now() + timedelta(days=1),
            location_name="Central cafe",
        )
        reminder = DatingDatePlanReminder.objects.create(
            date_plan=date_plan,
            recipient=counterpart,
            reminder_type=DatingDatePlanReminder.ReminderType.ONE_DAY,
            scheduled_for=timezone.now() + timedelta(hours=12),
        )
        DatingConversationPresence.objects.create(
            user=self.user, conversation=conversation, active=True, last_seen_at=timezone.now()
        )
        device_presence = DatingDevicePresence.objects.create(
            user=self.user, conversation=conversation, device_id="runtime-minor-test",
            active=True, last_seen_at=timezone.now(),
        )
        correction = IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date.today().replace(year=date.today().year - 16),
            reason="My original birth date was entered incorrectly.",
        )
        reviewer = NexoraUser.objects.create(
            email="security-reviewer-minor@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        ControlPlanePrincipal.objects.create(
            user=reviewer,
            role=ControlPlaneRole.SECURITY_ADMIN,
            enabled=True,
        )
        session = self.client.session
        session["control_plane_user_id"] = str(reviewer.id)
        session.save()

        response = self.client.post(
            f"/ops/identity/birth-date-corrections/{correction.id}/",
            {"decision": "approve", "review_note": "Reviewed the submitted correction."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        profile.refresh_from_db()
        match.refresh_from_db()
        conversation.refresh_from_db()
        device_presence.refresh_from_db()
        date_plan.refresh_from_db()
        reminder.refresh_from_db()
        self.assertEqual(profile.birth_date, correction.requested_birth_date)
        self.assertFalse(profile.discovery_enabled)
        self.assertFalse(match.active)
        self.assertFalse(conversation.active)
        self.assertFalse(device_presence.active)
        self.assertEqual(date_plan.status, DatingDatePlan.Status.CANCELLED)
        self.assertEqual(reminder.status, DatingDatePlanReminder.Status.CANCELLED)

    def test_approved_underage_correction_disables_discovery(self):
        profile = DatingProfile.objects.create(
            user=self.user,
            display_name="Birth Date Owner",
            birth_date=self.user.birth_date,
            discovery_enabled=True,
        )
        correction = IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date(2010, 2, 3),
            reason="The originally recorded birth date is incorrect.",
        )
        reviewer = NexoraUser.objects.create(
            email="underage-security-reviewer@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        ControlPlanePrincipal.objects.create(
            user=reviewer,
            role=ControlPlaneRole.SECURITY_ADMIN,
            enabled=True,
        )
        session = self.client.session
        session["control_plane_user_id"] = str(reviewer.id)
        session.save()

        response = self.client.post(
            f"/ops/identity/birth-date-corrections/{correction.id}/",
            {"decision": "approve", "review_note": "Reviewed the correction request."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        profile.refresh_from_db()
        self.assertEqual(self.user.birth_date, date(2010, 2, 3))
        self.assertEqual(self.user.birth_date_source, "reviewed_correction")
        self.assertIsNone(self.user.birth_date_verified_at)
        self.assertFalse(profile.discovery_enabled)

    def test_rejected_correction_does_not_change_birth_date(self):
        correction = IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date(1994, 2, 3),
            reason="My original birth date was entered incorrectly.",
        )
        reviewer = NexoraUser.objects.create(
            email="security-reviewer@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        ControlPlanePrincipal.objects.create(
            user=reviewer,
            role=ControlPlaneRole.SECURITY_ADMIN,
            enabled=True,
        )
        session = self.client.session
        session["control_plane_user_id"] = str(reviewer.id)
        session.save()

        response = self.client.post(
            f"/ops/identity/birth-date-corrections/{correction.id}/",
            {"decision": "reject", "review_note": "Evidence does not support the requested change."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        correction.refresh_from_db()
        self.assertEqual(self.user.birth_date, date(1995, 1, 1))
        self.assertEqual(correction.status, IdentityBirthDateCorrectionRequest.Status.REJECTED)
        owner_status = self.client.get("/api/v1/identity/birth-date/")
        self.assertEqual(owner_status.status_code, 200)
        self.assertEqual(owner_status.data["latest_correction"]["status"], "rejected")
        self.assertIsNone(owner_status.data["pending_correction"])

    def test_day_date_onboarding_writes_birth_date_to_canonical_identity(self):
        new_user = NexoraUser.objects.create(
            email="new-birthdate-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        client = APIClient()
        client.force_authenticate(user=new_user)

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {"birth_date": "1996-04-05", "discovery_enabled": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        new_user.refresh_from_db()
        self.assertEqual(new_user.birth_date, date(1996, 4, 5))
        self.assertEqual(new_user.birth_date_source, "self_declared")

    def test_day_date_onboarding_stores_accurate_minor_birth_date_and_disables_discovery(self):
        minor = NexoraUser.objects.create(
            email="minor-onboarding@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        client = APIClient()
        client.force_authenticate(user=minor)

        response = client.patch(
            "/api/v1/dating/profile/me/",
            {
                "birth_date": date.today().replace(year=date.today().year - 16).isoformat(),
                "discovery_enabled": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        minor.refresh_from_db()
        profile = DatingProfile.objects.get(user=minor)
        self.assertEqual(minor.birth_date, profile.birth_date)
        self.assertFalse(profile.discovery_enabled)
        self.assertEqual(response.data["age"], 16)

        discovery = client.get("/api/v1/dating/discovery/")
        self.assertEqual(discovery.status_code, 403)

    def test_security_reviewer_cannot_review_own_request(self):
        correction = IdentityBirthDateCorrectionRequest.objects.create(
            user=self.user,
            previous_birth_date=self.user.birth_date,
            requested_birth_date=date(1994, 2, 3),
            reason="My original birth date was entered incorrectly.",
        )
        ControlPlanePrincipal.objects.create(
            user=self.user,
            role=ControlPlaneRole.SECURITY_ADMIN,
            enabled=True,
        )
        session = self.client.session
        session["control_plane_user_id"] = str(self.user.id)
        session.save()

        response = self.client.post(
            f"/ops/identity/birth-date-corrections/{correction.id}/",
            {"decision": "approve", "review_note": "Reviewed supporting evidence."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        correction.refresh_from_db()
        self.assertEqual(self.user.birth_date, date(1995, 1, 1))
        self.assertEqual(correction.status, IdentityBirthDateCorrectionRequest.Status.PENDING)

    def test_review_queue_requires_security_management_permission(self):
        response = self.client.get("/ops/identity/birth-date-corrections/")

        self.assertEqual(response.status_code, 403)

    def test_dating_profile_owner_can_read_their_exact_birth_date(self):
        DatingProfile.objects.create(
            user=self.user,
            display_name="Birth Date Owner",
            birth_date=self.user.birth_date,
            discovery_enabled=False,
        )

        response = self.client.get("/api/v1/dating/profile/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["birth_date"], "1995-01-01")
