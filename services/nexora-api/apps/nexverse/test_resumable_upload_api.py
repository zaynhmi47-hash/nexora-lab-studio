from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.nexverse import upload_api
from apps.nexverse.assets import NexverseUploadSession
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.providers.resumable_storage import ProviderUploadState


class NexverseResumableUploadApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(pk=uuid4(), is_authenticated=True)
        self.session_id = uuid4()
        self.session = Mock()
        self.session.pk = self.session_id
        self.session.status = NexverseUploadSession.Status.CREATED
        self.session.expires_at = timezone.now() + timedelta(minutes=10)
        self.session.expected_size_bytes = 1024 * 1024
        self.session.expected_sha256 = ""
        self.session.content_type = "application/pdf"
        self.session.storage_path = "nexverse/firebase-user/uploads/example.pdf"
        self.session.resumable_session_uri_encrypted = ""
        self.session.resumable_offset_bytes = 0
        self.session.resumable_chunk_size_bytes = 5 * 1024 * 1024
        self.query = Mock()
        self.query.filter.return_value.first.return_value = self.session
        self.manager = Mock()
        self.manager.select_for_update.return_value = self.query
        self.manager.filter.return_value.first.return_value = self.session
        self.manager.filter.return_value.select_related.return_value.first.return_value = self.session
        self.manager_cls = patch.object(
            upload_api.NexverseUploadSession,
            "objects",
            self.manager,
        )
        self.manager_cls.start()

    def tearDown(self):
        self.manager_cls.stop()

    def request(self, method, path, data=None, **kwargs):
        request = getattr(self.factory, method)(path, data=data, **kwargs)
        force_authenticate(request, user=self.user)
        return request

    def test_terminal_cleanup_discards_encrypted_provider_credentials(self):
        self.session.resumable_session_uri_encrypted = "encrypted-bearer-token"
        self.session.resumable_offset_bytes = 4096
        self.session.resumable_session_created_at = timezone.now()

        upload_api._clear_resumable_state(self.session)

        self.assertEqual(self.session.resumable_session_uri_encrypted, "")
        self.assertEqual(self.session.resumable_offset_bytes, 0)
        self.assertIsNone(self.session.resumable_session_created_at)


    @patch("apps.nexverse.upload_api.hashlib.sha256")
    def test_sha256_storage_object_streams_in_bounded_chunks(self, sha256_factory):
        import io

        payload = b"nexverse-checksum-payload"
        stream = io.BytesIO(payload)
        blob = Mock()
        blob.open.return_value = MagicMock()
        blob.open.return_value.__enter__.return_value = stream
        storage = Mock()
        storage.bucket.blob.return_value = blob
        digest = Mock()
        digest.hexdigest.return_value = "f" * 64
        sha256_factory.return_value = digest
        reference = ObjectReference(namespace="nexverse", key="uploads/book.pdf")

        result = upload_api._sha256_storage_object(storage, reference)

        self.assertEqual(result, "f" * 64)
        storage.bucket.blob.assert_called_once_with("nexverse/uploads/book.pdf")
        blob.open.assert_called_once_with("rb", chunk_size=1024 * 1024)
        digest.update.assert_called_once_with(payload)

    def test_sha256_validation_rejects_malformed_digest(self):
        self.assertFalse(upload_api._is_valid_sha256("not-a-sha256"))
        self.assertFalse(upload_api._is_valid_sha256("a" * 63))
        self.assertFalse(upload_api._is_valid_sha256("g" * 64))
        self.assertTrue(upload_api._is_valid_sha256("a" * 64))

    @patch("apps.nexverse.upload_api._sha256_storage_object")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_rejects_object_with_mismatched_sha256(self, registry_class, hash_object):
        self.session.expected_sha256 = "a" * 64
        storage = registry_class.return_value.storage.return_value
        storage.metadata.return_value = Mock(
            size_bytes=self.session.expected_size_bytes,
            content_type=self.session.content_type,
            checksum="md5",
        )
        hash_object.return_value = "b" * 64

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "UPLOAD_CHECKSUM_MISMATCH")
        self.assertEqual(self.session.status, NexverseUploadSession.Status.REJECTED)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "")

    @patch("apps.nexverse.upload_api._sha256_storage_object")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_accepts_matching_sha256(self, registry_class, hash_object):
        self.session.expected_sha256 = "a" * 64
        storage = registry_class.return_value.storage.return_value
        storage.metadata.return_value = Mock(
            size_bytes=self.session.expected_size_bytes,
            content_type=self.session.content_type,
            checksum="md5",
        )
        hash_object.return_value = "a" * 64

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.status, NexverseUploadSession.Status.UPLOADED)
        hash_object.assert_called_once_with(storage, ObjectReference(
            namespace="nexverse", key=self.session.storage_path.removeprefix("nexverse/")
        ))

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_clears_provider_credentials_after_metadata_verification(self, registry_class):
        self.session.resumable_session_uri_encrypted = "encrypted-bearer-token"
        self.session.resumable_offset_bytes = self.session.expected_size_bytes
        self.session.resumable_session_created_at = timezone.now()
        metadata = Mock(
            size_bytes=self.session.expected_size_bytes,
            content_type=self.session.content_type,
            checksum="verified-checksum",
        )
        registry_class.return_value.storage.return_value.metadata.return_value = metadata

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.status, NexverseUploadSession.Status.UPLOADED)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "")
        self.assertEqual(self.session.resumable_offset_bytes, 0)
        self.assertNotIn("encrypted-bearer-token", str(response.data))
        self.manager.select_for_update.assert_called()
        self.assertGreaterEqual(self.manager.select_for_update.call_count, 2)

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_rejects_a_live_verification_lease_without_provider_lookup(self, registry_class):
        self.session.status = NexverseUploadSession.Status.VERIFYING
        self.session.completion_verification_token = uuid4()
        self.session.completion_verification_started_at = timezone.now()

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "UPLOAD_VERIFICATION_IN_PROGRESS")
        registry_class.assert_not_called()

    def test_cancel_invalidates_an_in_flight_verification_lease(self):
        self.session.status = NexverseUploadSession.Status.VERIFYING
        self.session.completion_verification_token = uuid4()
        self.session.completion_verification_started_at = timezone.now()

        request = self.request("post", f"/creator/uploads/{self.session_id}/cancel/")
        response = upload_api.NexverseUploadCancelView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.status, NexverseUploadSession.Status.EXPIRED)
        self.assertIsNone(self.session.completion_verification_token)
        self.assertIsNone(self.session.completion_verification_started_at)

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_recovers_an_abandoned_verification_lease(self, registry_class):
        self.session.status = NexverseUploadSession.Status.VERIFYING
        self.session.completion_verification_token = uuid4()
        self.session.completion_verification_started_at = timezone.now() - timedelta(minutes=11)
        registry_class.return_value.storage.return_value.metadata.return_value = Mock(
            size_bytes=self.session.expected_size_bytes,
            content_type=self.session.content_type,
            checksum="verified-checksum",
        )

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.status, NexverseUploadSession.Status.UPLOADED)
        self.assertIsNone(self.session.completion_verification_token)

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_rejects_cancelled_session_without_provider_lookup(self, registry_class):
        self.session.status = NexverseUploadSession.Status.EXPIRED
        self.session.resumable_session_uri_encrypted = "stale-ciphertext"

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "UPLOAD_SESSION_INACTIVE")
        self.manager.select_for_update.assert_called_once()
        registry_class.assert_not_called()
        self.session.save.assert_not_called()

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_hides_session_owned_by_another_account(self, registry_class):
        self.query.filter.return_value.first.return_value = None

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 404)
        self.manager.select_for_update.assert_called_once()
        self.query.filter.assert_called_once_with(
            pk=self.session_id,
            owner=self.user,
            work__author__user=self.user,
            deleted_at__isnull=True,
        )
        registry_class.assert_not_called()

    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_complete_expires_session_and_clears_credentials_before_provider_lookup(
        self, registry_class
    ):
        self.session.expires_at = timezone.now() - timedelta(seconds=1)
        self.session.resumable_session_uri_encrypted = "expired-session-ciphertext"
        self.session.resumable_offset_bytes = 256 * 1024
        self.session.resumable_session_created_at = timezone.now()

        request = self.request("post", f"/creator/uploads/{self.session_id}/complete/")
        response = upload_api.NexverseUploadCompleteView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.data["code"], "UPLOAD_SESSION_EXPIRED")
        self.assertEqual(self.session.status, NexverseUploadSession.Status.EXPIRED)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "")
        self.assertEqual(self.session.resumable_offset_bytes, 0)
        self.assertIsNone(self.session.resumable_session_created_at)
        self.session.save.assert_called_once()
        registry_class.assert_not_called()

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY="test-key-placeholder",
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    @patch("apps.nexverse.upload_api.GoogleCloudResumableUploadTransport")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_start_creates_provider_session_without_exposing_ciphertext_or_uri(
        self, registry_class, transport_class
    ):
        self.session.resumable_session_uri_encrypted = ""
        registry_class.return_value.storage.return_value.bucket = Mock()
        transport_class.return_value.create_session.return_value = "encrypted-token"
        request = self.request("post", f"/creator/uploads/{self.session_id}/resumable/start/")
        response = upload_api.NexverseResumableUploadStartView.as_view()(
            request, session_id=self.session_id
        )
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("encrypted-token", str(response.data))
        self.assertNotIn("upload_id", str(response.data))
        self.assertEqual(response.data["acknowledgedOffsetBytes"], 0)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "encrypted-token")
        self.session.save.assert_called_once()

    @patch("apps.nexverse.upload_api.GoogleCloudResumableUploadTransport")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_status_persists_only_provider_acknowledged_offset(
        self, registry_class, transport_class
    ):
        self.session.resumable_session_uri_encrypted = "ciphertext"
        registry_class.return_value.storage.return_value.bucket = Mock()
        transport_class.return_value.get_status.return_value = ProviderUploadState(512, False)
        request = self.request("get", f"/creator/uploads/{self.session_id}/resumable/status/")
        response = upload_api.NexverseResumableUploadStatusView.as_view()(
            request, session_id=self.session_id
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["acknowledgedOffsetBytes"], 512)
        self.assertEqual(self.session.resumable_offset_bytes, 512)

    def test_chunk_rejects_malformed_content_range_before_database_access(self):
        request = self.request(
            "put",
            f"/creator/uploads/{self.session_id}/resumable/chunks/",
            data=b"x" * 16,
            content_type="application/octet-stream",
            HTTP_CONTENT_RANGE="bytes nope",
        )
        response = upload_api.NexverseResumableUploadChunkView.as_view()(
            request, session_id=self.session_id
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_CONTENT_RANGE")
        self.manager.select_for_update.assert_not_called()

    def test_chunk_rejects_non_aligned_non_final_chunk(self):
        self.session.resumable_session_uri_encrypted = "ciphertext"
        request = self.request(
            "put",
            f"/creator/uploads/{self.session_id}/resumable/chunks/",
            data=b"x" * 16,
            content_type="application/octet-stream",
            HTTP_CONTENT_RANGE=f"bytes 0-15/{self.session.expected_size_bytes}",
        )
        response = upload_api.NexverseResumableUploadChunkView.as_view()(
            request, session_id=self.session_id
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_CHUNK_ALIGNMENT")

    @patch("apps.nexverse.upload_api.GoogleCloudResumableUploadTransport")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_chunk_persists_provider_acknowledgement_not_client_claim(
        self, registry_class, transport_class
    ):
        self.session.resumable_session_uri_encrypted = "ciphertext"
        registry_class.return_value.storage.return_value.bucket = Mock()
        transport = transport_class.return_value
        transport.get_status.return_value = ProviderUploadState(0, False)
        transport.upload_chunk.return_value = ProviderUploadState(256 * 1024, False)
        request = self.request(
            "put",
            f"/creator/uploads/{self.session_id}/resumable/chunks/",
            data=b"x" * (256 * 1024),
            content_type="application/octet-stream",
            HTTP_CONTENT_RANGE=f"bytes 0-{(256 * 1024) - 1}/{self.session.expected_size_bytes}",
        )
        response = upload_api.NexverseResumableUploadChunkView.as_view()(
            request, session_id=self.session_id
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["acknowledgedOffsetBytes"], 256 * 1024)
        self.assertEqual(self.session.resumable_offset_bytes, 256 * 1024)
        transport.upload_chunk.assert_called_once()


    def test_cancel_locks_session_and_clears_provider_credential_atomically(self):
        self.session.resumable_session_uri_encrypted = "encrypted-bearer-token"
        self.session.resumable_offset_bytes = 256 * 1024
        self.session.resumable_session_created_at = timezone.now()

        request = self.request("post", f"/creator/uploads/{self.session_id}/cancel/")
        response = upload_api.NexverseUploadCancelView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.status, NexverseUploadSession.Status.EXPIRED)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "")
        self.assertEqual(self.session.resumable_offset_bytes, 0)
        self.assertIsNone(self.session.resumable_session_created_at)
        self.manager.select_for_update.assert_called_once()
        self.session.save.assert_called_once()
        self.assertNotIn("encrypted-bearer-token", str(response.data))

    def test_cancel_hides_session_owned_by_another_account(self):
        self.query.filter.return_value.first.return_value = None

        request = self.request("post", f"/creator/uploads/{self.session_id}/cancel/")
        response = upload_api.NexverseUploadCancelView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 404)
        self.manager.select_for_update.assert_called_once()
        self.query.filter.assert_called_once_with(
            pk=self.session_id,
            owner=self.user,
            work__author__user=self.user,
            deleted_at__isnull=True,
        )

    def test_cancel_is_idempotent_for_expired_session_and_clears_stale_ciphertext(self):
        self.session.status = NexverseUploadSession.Status.EXPIRED
        self.session.resumable_session_uri_encrypted = "stale-ciphertext"
        self.session.resumable_offset_bytes = 512
        self.session.resumable_session_created_at = timezone.now()

        request = self.request("post", f"/creator/uploads/{self.session_id}/cancel/")
        response = upload_api.NexverseUploadCancelView.as_view()(
            request, session_id=self.session_id
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.session.resumable_session_uri_encrypted, "")
        self.assertEqual(self.session.resumable_offset_bytes, 0)
        self.assertIsNone(self.session.resumable_session_created_at)
        self.manager.select_for_update.assert_called_once()
        self.session.save.assert_called_once()
        self.assertNotIn("stale-ciphertext", str(response.data))


    @patch("apps.nexverse.upload_api.record_control_plane_audit")
    @patch("apps.nexverse.upload_api.FirebaseProviderRegistry")
    def test_chunk_provider_failure_records_sanitized_transfer_incident(self, registry_class, audit):
        from infrastructure.firebase.providers.resumable_storage import ResumableUploadProviderError

        self.session.resumable_session_uri_encrypted = "encrypted-bearer-token"
        self.session.expected_size_bytes = 4
        self.session.resumable_offset_bytes = 0
        transport = Mock()
        transport.get_status.return_value = ProviderUploadState(0, False)
        transport.upload_chunk.side_effect = ResumableUploadProviderError(
            "provider response contains no safe diagnostic details"
        )
        registry_class.return_value.storage.return_value.bucket = Mock()
        with patch(
            "apps.nexverse.upload_api.GoogleCloudResumableUploadTransport",
            return_value=transport,
        ):
            request = self.request(
                "put",
                f"/creator/uploads/{self.session_id}/resumable/chunks/",
                data=b"data",
                content_type="application/octet-stream",
                HTTP_CONTENT_RANGE="bytes 0-3/4",
            )
            request.META["CONTENT_LENGTH"] = "4"
            response = upload_api.NexverseResumableUploadChunkView.as_view()(
                request,
                session_id=self.session_id,
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["code"], "RESUMABLE_CHUNK_FAILED")
        audit.assert_called_once()
        audit_kwargs = audit.call_args.kwargs
        self.assertEqual(
            audit_kwargs["event_type"],
            upload_api.ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
        )
        self.assertEqual(audit_kwargs["metadata"]["failure_stage"], "chunk_transfer")
        self.assertEqual(audit_kwargs["metadata"]["error_type"], "ResumableUploadProviderError")
        self.assertNotIn("encrypted-bearer-token", str(audit_kwargs))
        self.assertNotIn("provider response", str(audit_kwargs))
