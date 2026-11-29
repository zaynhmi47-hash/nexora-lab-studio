from hashlib import sha256
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

from django.test import SimpleTestCase

from .manuscript_extraction_worker import _extract_in_isolated_process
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



class ManuscriptExtractionProcessTests(SimpleTestCase):
    @patch("apps.nexverse.manuscript_extraction_worker.subprocess.run")
    def test_parser_runs_with_hard_process_timeout(self, run):
        run.return_value = CompletedProcess(
            args=[], returncode=0,
            stdout=b'[{"title":"Bab 1","content":"Isi"}]',
            stderr=b"",
        )
        result = _extract_in_isolated_process(b"Isi", "text/plain", "draft.txt")
        self.assertEqual(result[0]["title"], "Bab 1")
        self.assertEqual(run.call_args.kwargs["timeout"], 90)
        self.assertEqual(run.call_args.kwargs["input"], b"Isi")

    @patch("apps.nexverse.manuscript_extraction_worker.subprocess.run")
    def test_process_timeout_becomes_retryable_worker_error(self, run):
        run.side_effect = TimeoutExpired(cmd="isolated-parser", timeout=90)
        with self.assertRaisesRegex(RuntimeError, "exceeded 90 seconds"):
            _extract_in_isolated_process(b"data", "application/pdf", "draft.pdf")

    @patch("apps.nexverse.manuscript_extraction_worker.subprocess.run")
    def test_invalid_document_is_a_terminal_validation_error(self, run):
        run.return_value = CompletedProcess(
            args=[], returncode=2, stdout=b"", stderr=b"Invalid PDF"
        )
        with self.assertRaisesRegex(ValueError, "Invalid PDF"):
            _extract_in_isolated_process(b"data", "application/pdf", "draft.pdf")

    @patch("apps.nexverse.manuscript_extraction_worker.subprocess.run")
    def test_parser_output_over_limit_is_rejected(self, run):
        run.return_value = CompletedProcess(
            args=[], returncode=0,
            stdout=b"x" * (8 * 1024 * 1024 + 1),
            stderr=b"",
        )
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            _extract_in_isolated_process(b"data", "text/plain", "draft.txt")



class ManuscriptOCRBoundsTests(SimpleTestCase):
    def test_native_text_pages_do_not_require_ocr_runtime(self):
        from .manuscript_ocr import extract_scanned_pdf_pages

        self.assertEqual(
            extract_scanned_pdf_pages(b"unused", ["A" * 40, "Native PDF text"]),
            {},
        )

    def test_rejects_more_than_fifty_scanned_pages(self):
        from .manuscript_ocr import extract_scanned_pdf_pages

        with self.assertRaisesRegex(ValueError, "lebih dari 50"):
            extract_scanned_pdf_pages(b"unused", [""] * 51)
