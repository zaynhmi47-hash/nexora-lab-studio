from types import SimpleNamespace
from unittest.mock import Mock

from cryptography.fernet import Fernet
from django.test import SimpleTestCase, override_settings

from infrastructure.common.types import ObjectReference

from infrastructure.firebase.providers.resumable_storage import (
    CHUNK_ALIGNMENT_BYTES,
    GoogleCloudResumableUploadTransport,
    ResumableUploadConflict,
    ResumableUploadProviderError,
)


class GoogleCloudResumableUploadTransportTests(SimpleTestCase):
    def setUp(self):
        self.uri = "https://storage.googleapis.com/upload/storage/v1/b/test/o?upload_id=secret"
        self.key = Fernet.generate_key().decode("ascii")
        self.settings = override_settings(
            NEXVERSE_RESUMABLE_ENCRYPTION_KEY=self.key,
            NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
        )
        self.settings.enable()
        self.addCleanup(self.settings.disable)
        self.blob = Mock()
        self.blob.create_resumable_upload_session.return_value = self.uri
        self.bucket = Mock()
        self.bucket.blob.return_value = self.blob
        self.http = Mock()
        self.transport = GoogleCloudResumableUploadTransport(
            self.bucket,
            http_session=self.http,
        )
        self.reference = ObjectReference(namespace="nexverse", key="creator/uploads/file.pdf")

    def response(self, status_code, headers=None):
        return SimpleNamespace(status_code=status_code, headers=headers or {})

    def test_create_session_encrypts_uri_and_uses_create_only_precondition(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        self.assertNotEqual(ciphertext, self.uri)
        self.assertNotIn("upload_id", ciphertext)
        self.bucket.blob.assert_called_once_with("nexverse/creator/uploads/file.pdf")
        self.blob.create_resumable_upload_session.assert_called_once_with(
            content_type="application/pdf",
            size=1024,
            if_generation_match=0,
            timeout=30,
        )

    def test_status_uses_provider_acknowledged_range(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        self.http.put.return_value = self.response(308, {"Range": "bytes=0-511"})
        state = self.transport.get_status(ciphertext, expected_size_bytes=1024)
        self.assertEqual(state.acknowledged_offset_bytes, 512)
        self.assertFalse(state.complete)
        args, kwargs = self.http.put.call_args
        self.assertEqual(args[0], self.uri)
        self.assertEqual(kwargs["headers"]["Content-Range"], "bytes */1024")
        self.assertFalse(kwargs["allow_redirects"])

    def test_status_without_range_means_zero_bytes_committed(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        self.http.put.return_value = self.response(308)
        state = self.transport.get_status(ciphertext, expected_size_bytes=1024)
        self.assertEqual(state.acknowledged_offset_bytes, 0)
        self.assertFalse(state.complete)

    def test_chunk_upload_uses_exact_range_and_returns_offset(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=CHUNK_ALIGNMENT_BYTES * 2,
        )
        self.http.put.return_value = self.response(
            308,
            {"Range": f"bytes=0-{CHUNK_ALIGNMENT_BYTES - 1}"},
        )
        state = self.transport.upload_chunk(
            ciphertext,
            b"x" * CHUNK_ALIGNMENT_BYTES,
            start_offset_bytes=0,
            expected_offset_bytes=0,
            expected_size_bytes=CHUNK_ALIGNMENT_BYTES * 2,
        )
        self.assertEqual(state.acknowledged_offset_bytes, CHUNK_ALIGNMENT_BYTES)
        args, kwargs = self.http.put.call_args
        self.assertEqual(args[0], self.uri)
        self.assertEqual(
            kwargs["headers"]["Content-Range"],
            f"bytes 0-{CHUNK_ALIGNMENT_BYTES - 1}/{CHUNK_ALIGNMENT_BYTES * 2}",
        )

    def test_chunk_upload_rejects_stale_client_offset(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        with self.assertRaises(ResumableUploadConflict):
            self.transport.upload_chunk(
                ciphertext,
                b"x" * 1024,
                start_offset_bytes=0,
                expected_offset_bytes=512,
                expected_size_bytes=1024,
            )
        self.http.put.assert_not_called()

    def test_chunk_upload_rejects_unaligned_non_final_chunk(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=CHUNK_ALIGNMENT_BYTES * 2,
        )
        with self.assertRaises(ResumableUploadProviderError):
            self.transport.upload_chunk(
                ciphertext,
                b"x" * (CHUNK_ALIGNMENT_BYTES - 1),
                start_offset_bytes=0,
                expected_offset_bytes=0,
                expected_size_bytes=CHUNK_ALIGNMENT_BYTES * 2,
            )
        self.http.put.assert_not_called()

    def test_provider_completion_returns_full_offset(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        self.http.put.return_value = self.response(200)
        state = self.transport.get_status(ciphertext, expected_size_bytes=1024)
        self.assertEqual(state.acknowledged_offset_bytes, 1024)
        self.assertTrue(state.complete)

    def test_unexpected_provider_status_does_not_expose_uri(self):
        ciphertext = self.transport.create_session(
            self.reference,
            content_type="application/pdf",
            expected_size_bytes=1024,
        )
        self.http.put.return_value = self.response(403)
        with self.assertRaises(ResumableUploadProviderError) as raised:
            self.transport.get_status(ciphertext, expected_size_bytes=1024)
        self.assertNotIn("upload_id", str(raised.exception))
