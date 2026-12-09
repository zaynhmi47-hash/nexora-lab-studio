from datetime import timedelta
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import timezone

from apps.control_plane.nexverse_upload_recovery import upload_recovery_policy
from apps.nexverse.assets import NexverseUploadSession


class NexverseUploadRecoveryPolicyTests(SimpleTestCase):
    def setUp(self):
        self.now = timezone.now()
        self.session = SimpleNamespace(
            status=NexverseUploadSession.Status.CREATED,
            expires_at=self.now + timedelta(minutes=10),
            resumable_session_uri_encrypted="encrypted-provider-session",
        )

    def test_valid_backend_resumable_session_allows_status_reconciliation_only(self):
        policy = upload_recovery_policy(
            session=self.session,
            failure_stage="chunk_transfer",
            now=self.now,
        )
        self.assertEqual(policy["action"], "reconcile_provider_status")
        self.assertFalse(policy["retry_transfer_allowed"])
        self.assertIn("offset", policy["reason"])

    def test_expired_session_requires_creator_to_start_a_new_session(self):
        self.session.expires_at = self.now - timedelta(seconds=1)
        policy = upload_recovery_policy(
            session=self.session,
            failure_stage="chunk_transfer",
            now=self.now,
        )
        self.assertEqual(policy["action"], "none")
        self.assertEqual(policy["reason_code"], "session_expired")

    def test_session_without_provider_uri_cannot_be_reconciled(self):
        self.session.resumable_session_uri_encrypted = ""
        policy = upload_recovery_policy(
            session=self.session,
            failure_stage="resumable_start",
            now=self.now,
        )
        self.assertEqual(policy["reason_code"], "provider_session_unavailable")

    def test_terminal_asset_lifecycle_cannot_resume_transfer(self):
        self.session.status = NexverseUploadSession.Status.FAILED
        policy = upload_recovery_policy(
            session=self.session,
            failure_stage="chunk_transfer",
            now=self.now,
        )
        self.assertEqual(policy["reason_code"], "lifecycle_not_resumable")

    def test_unknown_failure_stage_has_no_operator_action(self):
        policy = upload_recovery_policy(
            session=self.session,
            failure_stage="malware_scan",
            now=self.now,
        )
        self.assertEqual(policy["reason_code"], "failure_stage_not_supported")
        self.assertEqual(policy["action"], "none")

    def test_missing_session_has_no_operator_action(self):
        policy = upload_recovery_policy(
            session=None,
            failure_stage="chunk_transfer",
            now=self.now,
        )
        self.assertEqual(policy["reason_code"], "session_not_found")
        self.assertEqual(policy["action"], "none")
