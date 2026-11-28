from hashlib import sha256

from django.test import SimpleTestCase

from .manuscript_pipeline import validate_extraction_result


class ManuscriptExtractionResultIntegrityTests(SimpleTestCase):
    def setUp(self):
        self.payload = b'{"proposals":[{"title":"Bab 1","content":"Isi"}]}'
        self.digest = sha256(self.payload).hexdigest()

    def test_accepts_matching_size_and_sha256(self):
        self.assertTrue(
            validate_extraction_result(self.payload, len(self.payload), self.digest)
        )

    def test_rejects_changed_payload(self):
        self.assertFalse(
            validate_extraction_result(self.payload + b" ", len(self.payload), self.digest)
        )

    def test_rejects_wrong_size(self):
        self.assertFalse(
            validate_extraction_result(self.payload, len(self.payload) + 1, self.digest)
        )

    def test_rejects_missing_digest(self):
        self.assertFalse(
            validate_extraction_result(self.payload, len(self.payload), "")
        )

    def test_rejects_payload_over_result_limit(self):
        oversized = b"x" * (8 * 1024 * 1024 + 1)
        self.assertFalse(
            validate_extraction_result(
                oversized, len(oversized), sha256(oversized).hexdigest()
            )
        )
