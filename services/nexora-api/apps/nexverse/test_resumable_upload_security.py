from cryptography.fernet import Fernet
from django.test import SimpleTestCase, override_settings

from apps.nexverse.resumable_upload_security import (
    ResumableSessionEncryptionError,
    decrypt_provider_session_uri,
    encrypt_provider_session_uri,
)


class NexverseResumableSessionEncryptionTests(SimpleTestCase):
    uri = "https://storage.googleapis.com/upload/storage/v1/b/private-bucket/o?uploadType=resumable&upload_id=secret-token"

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY="",
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    def test_encryption_fails_closed_without_configured_key(self):
        with self.assertRaises(ResumableSessionEncryptionError):
            encrypt_provider_session_uri(self.uri)

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY="not-a-valid-fernet-key",
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    def test_encryption_fails_closed_with_invalid_key(self):
        with self.assertRaises(ResumableSessionEncryptionError):
            encrypt_provider_session_uri(self.uri)

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    def test_uri_round_trips_as_ciphertext_and_is_not_stored_as_plaintext(self):
        encrypted = encrypt_provider_session_uri(self.uri)
        self.assertNotEqual(encrypted, self.uri)
        self.assertNotIn("secret-token", encrypted)
        self.assertEqual(decrypt_provider_session_uri(encrypted), self.uri)

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    def test_tampered_ciphertext_is_rejected(self):
        encrypted = encrypt_provider_session_uri(self.uri)
        tampered = encrypted[:-2] + "xx"
        with self.assertRaises(ResumableSessionEncryptionError):
            decrypt_provider_session_uri(tampered)

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=["storage.googleapis.com"],
    )
    def test_non_https_or_unapproved_host_is_rejected(self):
        for uri in (
            "http://storage.googleapis.com/upload?upload_id=secret",
            "https://attacker.example.test/upload?upload_id=secret",
            "https://user:password@storage.googleapis.com/upload?upload_id=secret",
            "https://storage.googleapis.com:bad/upload?upload_id=secret",
        ):
            with self.subTest(uri=uri):
                with self.assertRaises(ResumableSessionEncryptionError):
                    encrypt_provider_session_uri(uri)

    @override_settings(
        NEXVERSE_RESUMABLE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        NEXVERSE_RESUMABLE_ALLOWED_HOSTS=[],
    )
    def test_empty_provider_host_allowlist_rejects_uri(self):
        with self.assertRaises(ResumableSessionEncryptionError):
            encrypt_provider_session_uri(self.uri)
