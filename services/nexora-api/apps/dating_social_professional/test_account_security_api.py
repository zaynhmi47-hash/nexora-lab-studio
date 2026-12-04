from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .models import DatingAccountRiskProfile, DatingAccountSecurityEvent


class DatingAccountSecurityApiTests(APITestCase):
    url = "/api/v1/dating/account/security/"

    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="account-security@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="other-account-security@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=self.user)

    def test_security_summary_returns_only_public_summary_fields_for_current_user(self):
        DatingAccountRiskProfile.objects.create(
            user=self.user,
            score=87,
            level=DatingAccountRiskProfile.Level.HIGH,
            signals={"private_internal_signal": True},
        )
        DatingAccountSecurityEvent.objects.create(
            subject=self.user,
            event_type=DatingAccountSecurityEvent.Type.WARNING_ISSUED,
            metadata={"private_case_note": "must not be exposed"},
        )
        DatingAccountSecurityEvent.objects.create(
            subject=self.other_user,
            event_type=DatingAccountSecurityEvent.Type.STATUS_CHANGED,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["account_status"], NexoraUser.Status.ACTIVE)
        self.assertEqual(response.data["risk_level"], DatingAccountRiskProfile.Level.HIGH)
        self.assertIsNotNone(response.data["risk_profile_updated_at"])
        self.assertEqual(
            response.data["security_events"][0]["type"],
            DatingAccountSecurityEvent.Type.WARNING_ISSUED,
        )
        self.assertEqual(len(response.data["security_events"]), 1)
        self.assertNotIn("score", response.data)
        self.assertNotIn("signals", response.data)
        self.assertNotIn("metadata", response.data["security_events"][0])
        self.assertNotIn("subject_id", response.data["security_events"][0])

    def test_security_summary_defaults_to_low_without_risk_profile_and_caps_events(self):
        for _ in range(12):
            DatingAccountSecurityEvent.objects.create(
                subject=self.user,
                event_type=DatingAccountSecurityEvent.Type.ACCOUNT_REVIEWED,
            )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["risk_level"], DatingAccountRiskProfile.Level.LOW)
        self.assertIsNone(response.data["risk_profile_updated_at"])
        self.assertEqual(len(response.data["security_events"]), 10)

    def test_security_summary_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertIn(response.status_code, (401, 403))
