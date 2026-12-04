from datetime import timedelta
import json
from io import StringIO
from uuid import uuid4
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.identity.models import IdentityProviderAccount, NexoraUser
from .assets import NexverseUploadSession
from .asset_processing import AssetValidationError, inspect_asset
from .manuscript_pipeline import extract_chapter_proposals
from .malware_scanner import MalwareDetected, MalwareScannerUnavailable, scan_upload_bytes
from .models import NexverseAssetProcessingJob, NexverseAuthor, NexverseChapter, NexverseDocumentPageBookmark, NexverseModerator, NexverseReadingBookmark, NexverseWork
from .processing_worker import process_pending_nexverse_asset_jobs, refresh_nexverse_job_lease
from .reader_api import _parse_document_page_number
from .manuscript_extraction_worker import process_pending_nexverse_manuscript_extractions, refresh_nexverse_extraction_lease
from .processing_jobs import NexverseManuscriptExtractionJob
from infrastructure.common.types import ObjectReference
from infrastructure.storage.ports.object_storage import StorageAccessReference


class NexversePublicApiTests(APITestCase):
    def setUp(self):
        user = NexoraUser.objects.create(email="writer@example.test", status=NexoraUser.Status.ACTIVE)
        author = NexverseAuthor.objects.create(user=user, slug="writer", pen_name="Writer")
        self.work = NexverseWork.objects.create(
            author=author,
            slug="test-work",
            title="Test Work",
            status=NexverseWork.Status.PUBLISHED,
            review_status=NexverseWork.ReviewStatus.APPROVED,
            visibility=NexverseWork.Visibility.PUBLIC,
        )
        self.preview = NexverseChapter.objects.create(
            work=self.work,
            chapter_number=1,
            slug="chapter-one",
            title="Chapter One",
            content="A public preview.",
            is_free_preview=True,
            status=NexverseChapter.Status.PUBLISHED,
        )
        self.paid = NexverseChapter.objects.create(
            work=self.work,
            chapter_number=2,
            slug="chapter-two",
            title="Chapter Two",
            content="Premium content must remain private.",
            is_free_preview=False,
            status=NexverseChapter.Status.PUBLISHED,
        )

    def test_catalog_only_returns_public_published_work(self):
        NexverseWork.objects.create(
            author=self.work.author,
            slug="draft-work",
            title="Draft Work",
        )
        NexverseWork.objects.create(
            author=self.work.author,
            slug="unreviewed-published-work",
            title="Unreviewed Published Work",
            status=NexverseWork.Status.PUBLISHED,
            visibility=NexverseWork.Visibility.PUBLIC,
            review_status=NexverseWork.ReviewStatus.DRAFT,
        )
        response = self.client.get("/api/v1/nexverse/works/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["slug"], "test-work")

    def test_catalog_search_matches_author_pen_name(self):
        response = self.client.get("/api/v1/nexverse/works/?q=Writer")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["slug"] for item in response.data["items"]], ["test-work"])

    def test_work_detail_lists_chapter_metadata(self):
        response = self.client.get("/api/v1/nexverse/works/test-work/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["chapterCount"], 2)
        self.assertEqual(len(response.data["chapters"]), 2)
        self.assertNotIn("content", response.data["chapters"][0])

    def test_free_preview_content_is_available(self):
        response = self.client.get(
            f"/api/v1/nexverse/works/test-work/chapters/{self.preview.id}/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["content"], "A public preview.")

    def test_paid_chapter_content_is_not_exposed_without_entitlement(self):
        response = self.client.get(
            f"/api/v1/nexverse/works/test-work/chapters/{self.paid.id}/"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "ENTITLEMENT_REQUIRED")
        self.assertNotIn("content", response.data)



class NexverseUploadSessionApiTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="creator@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        IdentityProviderAccount.objects.create(
            user=self.user,
            provider="firebase",
            provider_subject="firebase-test-uid",
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="creator-test",
            pen_name="Creator Test",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="draft-work-test",
            title="Draft Work",
            synopsis="A test synopsis.",
        )
        self.client.force_authenticate(user=self.user)

    def post_upload(self, payload):
        return self.client.post(
            f"/api/v1/nexverse/creator/works/{self.work.id}/uploads/",
            data=payload,
            format="json",
        )

    def test_creator_can_create_private_pdf_upload_session(self):
        response = self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 1024,
        })

        self.assertEqual(response.status_code, 201)
        session = NexverseUploadSession.objects.get(pk=response.data["id"])
        self.assertEqual(session.owner, self.user)
        self.assertEqual(session.status, NexverseUploadSession.Status.CREATED)
        self.assertTrue(session.storage_path.startswith(
            "nexverse/firebase-test-uid/uploads/"
        ))

    def test_rejects_extension_and_mime_type_mismatch(self):
        response = self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "image/png",
            "sizeBytes": 1024,
        })

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "UNSUPPORTED_FILE_TYPE")
        self.assertEqual(NexverseUploadSession.objects.count(), 0)

    def test_rejects_upload_larger_than_limit(self):
        response = self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 50 * 1024 * 1024 + 1,
        })

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "FILE_SIZE_LIMIT")

    def test_limits_active_upload_sessions_per_creator(self):
        for index in range(5):
            NexverseUploadSession.objects.create(
                work=self.work,
                owner=self.user,
                asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
                original_filename=f"existing-{index}.pdf",
                content_type="application/pdf",
                expected_size_bytes=1024,
                storage_path=f"nexverse/firebase-test-uid/uploads/{index}/existing.pdf",
                expires_at=timezone.now() + timedelta(minutes=10),
            )

        response = self.post_upload({
            "assetType": "manuscript",
            "filename": "new.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 1024,
        })

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "ACTIVE_UPLOAD_LIMIT")
        self.assertEqual(NexverseUploadSession.objects.count(), 5)

    def test_other_user_cannot_create_session_for_work(self):
        other_user = NexoraUser.objects.create(
            email="other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=other_user)
        response = self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 1024,
        })

        self.assertEqual(response.status_code, 404)


    def test_creator_can_list_only_own_work_uploads_with_status_counts(self):
        created = self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 1024,
        })
        self.assertEqual(created.status_code, 201)

        response = self.client.get(
            f"/api/v1/nexverse/creator/works/{self.work.id}/uploads/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["filename"], "draft.pdf")
        self.assertEqual(response.data["items"][0]["status"], "created")
        self.assertEqual(response.data["counts"]["created"], 1)
        self.assertEqual(response.data["counts"]["uploaded"], 0)
        self.assertNotIn("storagePath", response.data["items"][0])

    def test_upload_library_supports_asset_type_filter(self):
        self.post_upload({
            "assetType": "cover",
            "filename": "cover.png",
            "contentType": "image/png",
            "sizeBytes": 1024,
        })
        self.post_upload({
            "assetType": "manuscript",
            "filename": "draft.pdf",
            "contentType": "application/pdf",
            "sizeBytes": 2048,
        })

        response = self.client.get(
            f"/api/v1/nexverse/creator/works/{self.work.id}/uploads/?assetType=cover"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["assetType"], "cover")

    def test_upload_library_rejects_unknown_filters(self):
        response = self.client.get(
            f"/api/v1/nexverse/creator/works/{self.work.id}/uploads/?status=unknown"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "INVALID_UPLOAD_STATUS")



class NexverseAssetProcessingApiTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="processor@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="processor",
            pen_name="Processor",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="processing-work",
            title="Processing Work",
        )
        self.client.force_authenticate(user=self.user)

    def make_uploaded_session(self, *, filename="chapter.txt", content_type="text/plain", data=b"Hello Nexverse"):
        return NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename=filename,
            content_type=content_type,
            expected_size_bytes=len(data),
            uploaded_size_bytes=len(data),
            storage_path="nexverse/processor/uploads/test/" + filename,
            status=NexverseUploadSession.Status.UPLOADED,
            expires_at=timezone.now() + timedelta(minutes=10),
            uploaded_at=timezone.now(),
        )

    def queue_processing(self, session):
        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{session.id}/process/",
            data={},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        session.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        job = NexverseAssetProcessingJob.objects.get(session=session)
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.QUEUED)
        return job

    def test_upload_library_exposes_safe_processing_job_state(self):
        session = self.make_uploaded_session()
        job = self.queue_processing(session)
        response = self.client.get(
            f"/api/v1/nexverse/creator/works/{self.work.id}/uploads/"
        )

        self.assertEqual(response.status_code, 200)
        item = next(value for value in response.data["items"] if value["id"] == str(session.id))
        self.assertEqual(item["processingJob"]["status"], "queued")
        self.assertEqual(item["processingJob"]["attempts"], 0)
        self.assertEqual(item["malwareScan"]["status"], "pending")
        self.assertIn("availableAt", item["processingJob"])
        self.assertNotIn("lastError", item["processingJob"])
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.QUEUED)

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", return_value="clamav")
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_valid_utf8_manuscript_is_processed_by_background_worker(self, registry, scanner):
        data = b"Hello Nexverse\nThis is a chapter."
        session = self.make_uploaded_session(data=data)
        self.queue_processing(session)
        registry.return_value.storage.return_value.download.return_value = data

        completed = process_pending_nexverse_asset_jobs(limit=10)

        self.assertEqual(completed, 1)
        session.refresh_from_db()
        job = NexverseAssetProcessingJob.objects.get(session=session)
        self.assertEqual(session.status, NexverseUploadSession.Status.READY)
        self.assertEqual(session.malware_scan_status, "clean")
        self.assertEqual(session.malware_scan_engine, "clamav")
        self.assertIsNotNone(session.malware_scanned_at)
        self.assertEqual(session.processing_metadata["format"], "TXT")
        self.assertGreater(session.processing_metadata["words"], 0)
        self.assertIsNotNone(session.processed_at)
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.COMPLETED)

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", return_value="clamav")
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_expired_worker_claim_cannot_overwrite_new_claim_result(self, registry, scanner):
        data = b"Valid manuscript data."
        session = self.make_uploaded_session(data=data)
        job = self.queue_processing(session)
        original_token = job.claim_token
        replacement_token = uuid4()

        def steal_claim(_reference):
            NexverseAssetProcessingJob.objects.filter(pk=job.pk).update(
                claim_token=replacement_token,
                locked_at=timezone.now(),
            )
            return data

        registry.return_value.storage.return_value.download.side_effect = steal_claim

        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1), 0)
        session.refresh_from_db()
        job.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.PROCESSING)
        self.assertEqual(job.claim_token, replacement_token)
        self.assertNotEqual(job.claim_token, original_token)
        self.assertIsNone(session.processed_at)

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", return_value="clamav")
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_mime_spoofed_pdf_is_rejected_by_worker(self, registry, scanner):
        data = b"not a pdf file"
        session = self.make_uploaded_session(
            filename="chapter.pdf",
            content_type="application/pdf",
            data=data,
        )
        self.queue_processing(session)
        registry.return_value.storage.return_value.download.return_value = data

        process_pending_nexverse_asset_jobs(limit=10)

        session.refresh_from_db()
        job = NexverseAssetProcessingJob.objects.get(session=session)
        self.assertEqual(session.status, NexverseUploadSession.Status.REJECTED)
        self.assertIn("signature", session.processing_error.lower())
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.FAILED)

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", side_effect=MalwareDetected("malware"))
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_malware_verdict_rejects_upload_before_ready(self, registry, scanner):
        data = b"infected payload"
        session = self.make_uploaded_session(data=data)
        self.queue_processing(session)
        registry.return_value.storage.return_value.download.return_value = data

        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1), 0)

        session.refresh_from_db()
        job = NexverseAssetProcessingJob.objects.get(session=session)
        self.assertEqual(session.status, NexverseUploadSession.Status.REJECTED)
        self.assertEqual(session.malware_scan_status, "infected")
        self.assertIsNotNone(session.malware_scanned_at)
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.FAILED)

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", side_effect=[MalwareScannerUnavailable("clamd offline"), "clamav"])
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_scanner_outage_retries_without_marking_upload_clean(self, registry, scanner):
        data = b"retry after scanner recovery"
        session = self.make_uploaded_session(data=data)
        job = self.queue_processing(session)
        registry.return_value.storage.return_value.download.return_value = data

        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1, max_attempts=3), 0)
        session.refresh_from_db()
        job.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        self.assertEqual(session.malware_scan_status, "pending")
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.QUEUED)

        NexverseAssetProcessingJob.objects.filter(pk=job.pk).update(available_at=timezone.now())
        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1, max_attempts=3), 1)
        session.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.READY)
        self.assertEqual(session.malware_scan_status, "clean")

    @patch("apps.nexverse.processing_worker.scan_upload_bytes", return_value="clamav")
    @patch("apps.nexverse.processing_worker.FirebaseProviderRegistry")
    def test_storage_failure_is_retried_by_worker(self, registry, scanner):
        data = b"Retry this manuscript."
        session = self.make_uploaded_session(data=data)
        job = self.queue_processing(session)
        registry.return_value.storage.return_value.download.side_effect = [
            RuntimeError("storage unavailable"),
            data,
        ]

        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1, max_attempts=3), 0)
        job.refresh_from_db()
        session.refresh_from_db()
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.QUEUED)
        self.assertEqual(job.attempts, 1)
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)

        NexverseAssetProcessingJob.objects.filter(pk=job.pk).update(available_at=timezone.now())
        self.assertEqual(process_pending_nexverse_asset_jobs(limit=1, max_attempts=3), 1)
        session.refresh_from_db()
        job.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.READY)
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.COMPLETED)
        self.assertEqual(job.attempts, 2)

    def test_legacy_ready_asset_can_only_return_to_processing_for_rescan(self):
        session = self.make_uploaded_session()
        session.status = NexverseUploadSession.Status.READY
        session.malware_scan_status = NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED
        session.save(update_fields=("status", "malware_scan_status", "updated_at"))
        job = NexverseAssetProcessingJob.objects.create(
            session=session,
            status=NexverseAssetProcessingJob.Status.COMPLETED,
            completed_at=timezone.now(),
        )

        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{session.id}/process/",
            data={},
            format="json",
        )

        self.assertEqual(response.status_code, 202, response.data)
        session.refresh_from_db()
        job.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        self.assertEqual(session.malware_scan_status, "pending")
        self.assertEqual(job.status, NexverseAssetProcessingJob.Status.QUEUED)

    def test_other_user_cannot_process_asset(self):
        session = self.make_uploaded_session()
        other_user = NexoraUser.objects.create(
            email="intruder@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=other_user)

        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{session.id}/process/",
            data={},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        # Authorization is checked before a processing job is created.
        self.assertEqual(NexverseAssetProcessingJob.objects.filter(session=session).count(), 0)


class NexverseAssetProcessingClaimTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="processing-claim@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="processing-claim",
            pen_name="Processing Claim",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="processing-claim-work",
            title="Processing Claim Work",
        )
        self.client.force_authenticate(user=self.user)

    def make_uploaded_session(self, *, filename="chapter.txt"):
        return NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename=filename,
            content_type="text/plain",
            expected_size_bytes=12,
            uploaded_size_bytes=12,
            storage_path=f"nexverse/processing-claim/uploads/{filename}",
            status=NexverseUploadSession.Status.UPLOADED,
            expires_at=timezone.now() + timedelta(minutes=10),
            uploaded_at=timezone.now(),
        )

    def queue_processing(self, session):
        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{session.id}/process/",
            data={},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        session.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        return NexverseAssetProcessingJob.objects.get(session=session)

    def test_processing_session_cannot_be_claimed_again(self):
        user = NexoraUser.objects.create(
            email="processing-claim@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=user,
            slug="processing-claim",
            pen_name="Processing Claim",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="processing-claim-work",
            title="Processing Claim Work",
        )
        session = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="chapter.txt",
            content_type="text/plain",
            expected_size_bytes=12,
            storage_path="nexverse/processing-claim/uploads/already-processing/chapter.txt",
            status=NexverseUploadSession.Status.PROCESSING,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        NexverseAssetProcessingJob.objects.create(session=session)
        self.client.force_authenticate(user=user)

        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{session.id}/process/",
            data={},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        session.refresh_from_db()
        self.assertEqual(session.status, NexverseUploadSession.Status.PROCESSING)
        # The existing durable job remains queued for the worker; the request must not duplicate it.
        self.assertEqual(NexverseAssetProcessingJob.objects.filter(session=session).count(), 1)

    def test_queue_inspection_reports_safe_queue_health(self):
        queued_session = self.make_uploaded_session(filename="queued.txt")
        self.queue_processing(queued_session)

        failed_session = self.make_uploaded_session(filename="failed.txt")
        failed_job = NexverseAssetProcessingJob.objects.create(
            session=failed_session,
            status=NexverseAssetProcessingJob.Status.FAILED,
            attempts=3,
            last_error="private provider credentials must not appear",
        )
        stale_session = self.make_uploaded_session(filename="stale.txt")
        stale_job = NexverseAssetProcessingJob.objects.create(
            session=stale_session,
            status=NexverseAssetProcessingJob.Status.PROCESSING,
            locked_at=timezone.now() - timedelta(minutes=30),
            claim_token=uuid4(),
        )

        output = StringIO()
        call_command(
            "inspect_nexverse_asset_queue",
            "--stale-after-minutes",
            "15",
            "--json",
            stdout=output,
        )
        summary = json.loads(output.getvalue())

        self.assertEqual(summary["queued"], 1)
        self.assertEqual(summary["queuedReady"], 1)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["processing"], 1)
        self.assertEqual(summary["processingStale"], 1)
        self.assertNotIn("last_error", summary)
        self.assertNotIn(failed_job.last_error, output.getvalue())
        self.assertEqual(stale_job.status, NexverseAssetProcessingJob.Status.PROCESSING)

    def test_queue_inspection_rejects_non_positive_stale_threshold(self):
        output = StringIO()
        with self.assertRaises(CommandError):
            call_command(
                "inspect_nexverse_asset_queue",
                "--stale-after-minutes",
                "0",
                stdout=output,
            )

    def test_lease_heartbeat_refreshes_only_the_current_claim(self):
        user = NexoraUser.objects.create(
            email="lease-heartbeat@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=user,
            slug="lease-heartbeat",
            pen_name="Lease Heartbeat",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="lease-heartbeat-work",
            title="Lease Heartbeat Work",
        )
        session = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="chapter.txt",
            content_type="text/plain",
            expected_size_bytes=12,
            storage_path="nexverse/lease-heartbeat/chapter.txt",
            status=NexverseUploadSession.Status.PROCESSING,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        token = uuid4()
        job = NexverseAssetProcessingJob.objects.create(
            session=session,
            status=NexverseAssetProcessingJob.Status.PROCESSING,
            claim_token=token,
            locked_at=timezone.now() - timedelta(minutes=5),
        )
        previous_lock = job.locked_at

        self.assertTrue(refresh_nexverse_job_lease(job.pk, token))
        job.refresh_from_db()
        self.assertGreater(job.locked_at, previous_lock)

        self.assertFalse(refresh_nexverse_job_lease(job.pk, uuid4()))
        job.refresh_from_db()
        self.assertEqual(job.claim_token, token)


class NexverseUploadCleanupCommandTests(APITestCase):
    def test_cleanup_deletes_only_expired_upload_objects(self):
        user = NexoraUser.objects.create(
            email="cleanup@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=user,
            slug="cleanup-author",
            pen_name="Cleanup Author",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="cleanup-work",
            title="Cleanup Work",
        )
        old = timezone.now() - timedelta(hours=3)
        expired = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="abandoned.pdf",
            content_type="application/pdf",
            expected_size_bytes=128,
            storage_path="nexverse/cleanup/uploads/expired/abandoned.pdf",
            status=NexverseUploadSession.Status.EXPIRED,
            expires_at=old,
        )
        NexverseUploadSession.objects.filter(pk=expired.pk).update(updated_at=old)
        uploaded = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="verified.pdf",
            content_type="application/pdf",
            expected_size_bytes=128,
            storage_path="nexverse/cleanup/uploads/uploaded/verified.pdf",
            status=NexverseUploadSession.Status.UPLOADED,
            expires_at=old,
        )

        with patch("apps.nexverse.management.commands.cleanup_nexverse_uploads.FirebaseProviderRegistry") as registry:
            call_command("cleanup_nexverse_uploads")
        storage = registry.return_value.storage.return_value
        storage.delete.assert_called_once()
        deleted_reference = storage.delete.call_args.args[0]
        self.assertEqual(deleted_reference.namespace, "nexverse")
        self.assertIn("expired/abandoned.pdf", deleted_reference.key)
        expired.refresh_from_db()
        uploaded.refresh_from_db()
        self.assertEqual(expired.status, NexverseUploadSession.Status.EXPIRED)
        self.assertEqual(uploaded.status, NexverseUploadSession.Status.UPLOADED)


class NexversePdfProcessingTests(APITestCase):
    @patch("apps.nexverse.asset_processing.PdfReader")
    def test_pdf_asset_inspection_records_page_count(self, reader_class):
        reader = reader_class.return_value
        reader.is_encrypted = False
        reader.pages = [object(), object(), object()]
        reader.metadata = None

        metadata = inspect_asset(
            b"%PDF-1.7\n%%EOF",
            asset_type="manuscript",
            content_type="application/pdf",
            filename="draft.pdf",
        )

        self.assertEqual(metadata["format"], "PDF")
        self.assertEqual(metadata["pageCount"], 3)

    @patch("apps.nexverse.asset_processing.PdfReader")
    def test_pdf_asset_inspection_rejects_encrypted_document(self, reader_class):
        reader = reader_class.return_value
        reader.is_encrypted = True
        reader.decrypt.return_value = 0

        with self.assertRaises(AssetValidationError):
            inspect_asset(
                b"%PDF-1.7\n%%EOF",
                asset_type="manuscript",
                content_type="application/pdf",
                filename="locked.pdf",
            )

    @patch("apps.nexverse.manuscript_pipeline.PdfReader")
    def test_pdf_extraction_proposes_chapters_from_text(self, reader_class):
        page = reader_class.return_value.pages.__getitem__.return_value
        page.extract_text.return_value = "BAB 1\nPembukaan cerita.\nBAB 2\nKelanjutan cerita."
        reader_class.return_value.is_encrypted = False
        reader_class.return_value.pages.__len__.return_value = 1
        reader_class.return_value.pages.__iter__.return_value = [page]

        proposals = extract_chapter_proposals(
            b"%PDF-1.7\n%%EOF",
            "application/pdf",
            "novel.pdf",
        )

        self.assertEqual([item["title"] for item in proposals], ["BAB 1", "BAB 2"])
        self.assertIn("Pembukaan cerita", proposals[0]["content"])

    @patch("apps.nexverse.manuscript_pipeline.extract_scanned_pdf_pages")
    @patch("apps.nexverse.manuscript_pipeline.PdfReader")
    def test_pdf_extraction_uses_ocr_for_sparse_text_pages(self, reader_class, ocr_pages):
        page = reader_class.return_value.pages.__getitem__.return_value
        page.extract_text.return_value = ""
        reader_class.return_value.is_encrypted = False
        reader_class.return_value.pages.__len__.return_value = 1
        reader_class.return_value.pages.__iter__.return_value = [page]
        ocr_pages.return_value = {0: "BAB 1\nHasil OCR halaman."}

        proposals = extract_chapter_proposals(
            b"%PDF-1.7\n%%EOF",
            "application/pdf",
            "scanned.pdf",
        )

        ocr_pages.assert_called_once_with(b"%PDF-1.7\n%%EOF", [""])
        self.assertEqual(proposals[0]["title"], "BAB 1")
        self.assertIn("Hasil OCR", proposals[0]["content"])

    @patch("apps.nexverse.manuscript_pipeline.extract_scanned_pdf_pages")
    @patch("apps.nexverse.manuscript_pipeline.PdfReader")
    def test_transient_ocr_engine_error_remains_retryable(self, reader_class, ocr_pages):
        page = reader_class.return_value.pages.__getitem__.return_value
        page.extract_text.return_value = ""
        reader_class.return_value.is_encrypted = False
        reader_class.return_value.pages.__len__.return_value = 1
        reader_class.return_value.pages.__iter__.return_value = [page]
        ocr_pages.side_effect = RuntimeError("OCR engine timed out")

        with self.assertRaisesRegex(RuntimeError, "timed out"):
            extract_chapter_proposals(
                b"%PDF-1.7\n%%EOF",
                "application/pdf",
                "scanned.pdf",
            )

    @patch("apps.nexverse.manuscript_pipeline.PdfReader")
    def test_pdf_extraction_rejects_more_than_500_pages(self, reader_class):
        reader_class.return_value.is_encrypted = False
        reader_class.return_value.pages.__len__.return_value = 501

        with self.assertRaisesMessage(ValueError, "500 halaman"):
            extract_chapter_proposals(
                b"%PDF-1.7\n%%EOF",
                "application/pdf",
                "large.pdf",
            )




class NexverseManuscriptExtractionQueueTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="async-extract@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="async-extract",
            pen_name="Async Extract",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="async-extract-work",
            title="Async Extract Work",
        )
        self.data = b"BAB 1\nPembukaan cerita.\nBAB 2\nKelanjutan cerita."
        self.session = NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="novel.txt",
            content_type="text/plain",
            expected_size_bytes=len(self.data),
            storage_path="nexverse/async-extract/novel.txt",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.client.force_authenticate(user=self.user)
        self.endpoint = f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"

    def test_extract_endpoint_queues_durable_job_idempotently(self):
        first = self.client.post(self.endpoint, data={}, format="json")
        second = self.client.post(self.endpoint, data={}, format="json")

        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.data["jobId"], second.data["jobId"])
        self.assertEqual(
            NexverseManuscriptExtractionJob.objects.filter(session=self.session).count(),
            1,
        )
        status_response = self.client.get(self.endpoint)
        self.assertEqual(status_response.status_code, 202)
        self.assertEqual(status_response.data["status"], "queued")

    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    def test_worker_stores_proposals_and_api_returns_them_after_completion(self, registry):
        job = NexverseManuscriptExtractionJob.objects.create(session=self.session)
        storage = registry.return_value.storage.return_value
        storage.download.return_value = self.data

        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 1)
        job.refresh_from_db()
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.COMPLETED)
        self.assertTrue(job.result_storage_key)
        self.assertGreater(job.result_bytes, 0)
        upload_request = storage.upload.call_args.args[0]
        stored_result = upload_request.content.getvalue()
        storage.download.return_value = stored_result
        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["totalChapters"], 2)
        self.assertEqual(response.data["proposals"][0]["title"], "BAB 1")

    def test_other_user_cannot_read_extraction_status_or_result(self):
        other = NexoraUser.objects.create(
            email="async-extract-intruder@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        NexverseManuscriptExtractionJob.objects.create(session=self.session)
        self.client.force_authenticate(user=other)

        response = self.client.get(self.endpoint)

        self.assertEqual(response.status_code, 404)

    def test_stale_extraction_claim_is_failed_after_attempt_budget(self):
        job = NexverseManuscriptExtractionJob.objects.create(
            session=self.session,
            status=NexverseManuscriptExtractionJob.Status.PROCESSING,
            attempts=3,
            claim_token=uuid4(),
            locked_at=timezone.now() - timedelta(minutes=30),
        )

        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.FAILED)
        self.assertIsNone(job.claim_token)
        self.assertIn("worker interruptions", job.last_error)

    def test_extraction_lease_refresh_is_fenced_by_claim_token(self):
        token = uuid4()
        job = NexverseManuscriptExtractionJob.objects.create(
            session=self.session,
            status=NexverseManuscriptExtractionJob.Status.PROCESSING,
            claim_token=token,
            locked_at=timezone.now() - timedelta(minutes=4),
        )
        previous = job.locked_at

        self.assertTrue(refresh_nexverse_extraction_lease(job.pk, token))
        job.refresh_from_db()
        self.assertGreater(job.locked_at, previous)
        self.assertFalse(refresh_nexverse_extraction_lease(job.pk, uuid4()))
        job.refresh_from_db()
        self.assertEqual(job.claim_token, token)

    def test_queue_inspection_includes_manuscript_extraction_counts(self):
        queued = NexverseManuscriptExtractionJob.objects.create(session=self.session)
        output = StringIO()
        call_command("inspect_nexverse_asset_queue", "--json", stdout=output)
        summary = json.loads(output.getvalue())

        self.assertEqual(summary["manuscriptExtractionQueued"], 1)
        self.assertEqual(summary["manuscriptExtractionProcessing"], 0)
        self.assertEqual(queued.status, NexverseManuscriptExtractionJob.Status.QUEUED)

    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    def test_worker_rejects_manuscript_changed_after_asset_validation(self, registry):
        self.session.processing_metadata = {"sha256": "not-the-upload-checksum"}
        self.session.save(update_fields=("processing_metadata", "updated_at"))
        job = NexverseManuscriptExtractionJob.objects.create(session=self.session)
        registry.return_value.storage.return_value.download.return_value = self.data

        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.FAILED)
        self.assertIn("Checksum", job.last_error)

    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    def test_worker_retries_transient_storage_failure(self, registry):
        job = NexverseManuscriptExtractionJob.objects.create(session=self.session)
        registry.return_value.storage.return_value.download.side_effect = RuntimeError("storage offline")

        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.QUEUED)
        self.assertEqual(job.attempts, 1)
        self.assertIsNone(job.claim_token)



class NexverseMalwareScannerTests(SimpleTestCase):
    @patch("apps.nexverse.malware_scanner.socket.create_connection")
    def test_scanner_connection_failure_is_not_treated_as_clean(self, connect):
        connect.side_effect = OSError("connection refused")
        with self.assertRaises(MalwareScannerUnavailable):
            scan_upload_bytes(b"safe-looking bytes")

    @patch("apps.nexverse.malware_scanner.socket.create_connection")
    def test_scanner_malware_verdict_raises_detection(self, connect):
        connection = connect.return_value.__enter__.return_value
        connection.recv.return_value = b"stream: Eicar-Test-Signature FOUND\0"
        with self.assertRaises(MalwareDetected):
            scan_upload_bytes(b"test payload")

    @patch("apps.nexverse.malware_scanner.socket.create_connection")
    def test_scanner_clean_verdict_returns_engine(self, connect):
        connection = connect.return_value.__enter__.return_value
        connection.recv.return_value = b"stream: OK\0"
        self.assertEqual(scan_upload_bytes(b"safe-looking bytes"), "clamav")

    @patch("apps.nexverse.malware_scanner.MAX_SCAN_BYTES", 4)
    def test_scanner_rejects_payload_over_upload_limit(self):
        with self.assertRaises(MalwareScannerUnavailable):
            scan_upload_bytes(b"12345")

    @patch("apps.nexverse.management.commands.check_nexverse_malware_scanner.scan_upload_bytes", return_value="clamav")
    def test_scanner_health_command_reports_clean_verdict(self, scan):
        output = StringIO()
        call_command("check_nexverse_malware_scanner", stdout=output)
        self.assertIn("returned a clean verdict", output.getvalue())
        scan.assert_called_once()


class NexverseCreatorAssetPreviewTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="preview-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="preview-owner",
            pen_name="Preview Owner",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="preview-work",
            title="Preview Work",
        )
        self.session = NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.COVER,
            original_filename="cover.png",
            content_type="image/png",
            expected_size_bytes=1024,
            uploaded_size_bytes=1024,
            storage_path="nexverse/preview-owner/uploads/preview/cover.png",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.client.force_authenticate(user=self.user)

    @patch("apps.nexverse.asset_delivery.FirebaseProviderRegistry")
    def test_clean_ready_asset_gets_five_minute_signed_url(self, registry):
        storage = registry.return_value.storage.return_value
        storage.create_access_reference.return_value = StorageAccessReference(
            reference=ObjectReference(namespace="nexverse", key="preview-owner/uploads/preview/cover.png"),
            expires_at=timezone.now() + timedelta(minutes=5),
            url="https://storage.example.test/signed-preview",
        )
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/preview/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["url"], "https://storage.example.test/signed-preview")
        self.assertEqual(response.data["expiresInSeconds"], 300)
        self.assertNotIn("storagePath", response.data)
        storage.create_access_reference.assert_called_once()

    @patch("apps.nexverse.asset_delivery.FirebaseProviderRegistry")
    def test_legacy_unscanned_asset_cannot_receive_preview_url(self, registry):
        self.session.malware_scan_status = NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED
        self.session.save(update_fields=("malware_scan_status", "updated_at"))
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/preview/"
        )
        self.assertEqual(response.status_code, 404)
        registry.return_value.storage.return_value.create_access_reference.assert_not_called()

    @patch("apps.nexverse.asset_delivery.FirebaseProviderRegistry")
    def test_other_creator_cannot_preview_asset(self, registry):
        other = NexoraUser.objects.create(
            email="not-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=other)
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/preview/"
        )
        self.assertEqual(response.status_code, 404)
        registry.return_value.storage.return_value.create_access_reference.assert_not_called()

    @patch("apps.nexverse.asset_delivery.FirebaseProviderRegistry")
    def test_manuscript_epub_does_not_get_inline_preview_url(self, registry):
        self.session.asset_type = NexverseUploadSession.AssetType.MANUSCRIPT
        self.session.content_type = "application/epub+zip"
        self.session.original_filename = "book.epub"
        self.session.save(update_fields=("asset_type", "content_type", "original_filename", "updated_at"))
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/preview/"
        )
        self.assertEqual(response.status_code, 415)
        registry.return_value.storage.return_value.create_access_reference.assert_not_called()


class NexversePublishedDocumentDeliveryTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="document-reader@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="document-writer",
            pen_name="Document Writer",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="document-work",
            title="Document Work",
            status=NexverseWork.Status.PUBLISHED,
            review_status=NexverseWork.ReviewStatus.APPROVED,
            visibility=NexverseWork.Visibility.PUBLIC,
        )
        self.chapter = NexverseChapter.objects.create(
            work=self.work,
            chapter_number=1,
            slug="chapter-one",
            title="Chapter One",
            content="Public document text.",
            is_free_preview=True,
            status=NexverseChapter.Status.PUBLISHED,
        )
        self.document = NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="document.pdf",
            content_type="application/pdf",
            expected_size_bytes=4096,
            uploaded_size_bytes=4096,
            storage_path="nexverse/document-writer/document.pdf",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            is_published_source=True,
            processing_metadata={"format": "PDF", "title": "Published edition", "pageCount": 12},
            expires_at=timezone.now() + timedelta(days=30),
        )

    @patch("apps.nexverse.api.FirebaseProviderRegistry")
    def test_public_reader_gets_short_lived_url_when_all_chapters_are_free(self, registry):
        storage = registry.return_value.storage.return_value
        storage.create_access_reference.return_value = StorageAccessReference(
            reference=ObjectReference(namespace="nexverse", key="document-writer/document.pdf"),
            expires_at=timezone.now() + timedelta(minutes=5),
            url="https://storage.example.test/published-document",
        )
        response = self.client.get("/api/v1/nexverse/works/document-work/document/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["documentId"], str(self.document.id))
        self.assertEqual(response.data["contentType"], "application/pdf")
        self.assertEqual(response.data["format"], "PDF")
        self.assertEqual(response.data["title"], "Published edition")
        self.assertEqual(response.data["pageCount"], 12)
        self.assertEqual(response.data["sizeBytes"], 4096)
        self.assertEqual(response.data["expiresInSeconds"], 300)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        storage.create_access_reference.assert_called_once()

    @patch("apps.nexverse.api.FirebaseProviderRegistry")
    def test_document_denied_if_any_published_chapter_is_premium(self, registry):
        self.chapter.is_free_preview = False
        self.chapter.save(update_fields=("is_free_preview", "updated_at"))
        response = self.client.get("/api/v1/nexverse/works/document-work/document/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "DOCUMENT_ENTITLEMENT_REQUIRED")
        registry.return_value.storage.return_value.create_access_reference.assert_not_called()

    @patch("apps.nexverse.api.FirebaseProviderRegistry")
    def test_document_not_delivered_for_legacy_unscanned_asset(self, registry):
        self.document.malware_scan_status = NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED
        self.document.save(update_fields=("malware_scan_status", "updated_at"))
        response = self.client.get("/api/v1/nexverse/works/document-work/document/")
        self.assertEqual(response.status_code, 404)
        registry.return_value.storage.return_value.create_access_reference.assert_not_called()

    def test_work_detail_reports_clean_document_availability(self):
        response = self.client.get("/api/v1/nexverse/works/document-work/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["documentAvailable"])

    def test_unreviewed_ready_upload_is_not_a_published_reader_document(self):
        self.document.is_published_source = False
        self.document.save(update_fields=("is_published_source", "updated_at"))
        detail = self.client.get("/api/v1/nexverse/works/document-work/")
        delivery = self.client.get("/api/v1/nexverse/works/document-work/document/")
        self.assertFalse(detail.data["documentAvailable"])
        self.assertEqual(delivery.status_code, 404)

    def test_pdf_page_progress_uses_server_page_count_and_syncs(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/progress/"
        initial = self.client.get(endpoint)
        self.assertEqual(initial.status_code, 200)
        self.assertIsNone(initial.data["item"])
        self.assertEqual(initial.data["totalPages"], 12)

        saved = self.client.put(endpoint, {"currentPage": 5}, format="json")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.data["item"]["currentPage"], 5)
        self.assertEqual(saved.data["item"]["totalPages"], 12)
        self.assertEqual(saved.data["item"]["progressPercent"], 42)

    def test_pdf_page_progress_rejects_out_of_range_page(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/progress/"
        response = self.client.put(endpoint, {"currentPage": 13}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_pdf_page_progress_hides_stale_position_when_page_count_changes(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/progress/"
        saved = self.client.put(endpoint, {"currentPage": 10}, format="json")
        self.assertEqual(saved.status_code, 200)
        self.document.processing_metadata = {"format": "PDF", "title": "Published edition", "pageCount": 8}
        self.document.save(update_fields=("processing_metadata", "updated_at"))

        refreshed = self.client.get(endpoint)
        self.assertEqual(refreshed.status_code, 200)
        self.assertIsNone(refreshed.data["item"])
        self.assertEqual(refreshed.data["totalPages"], 8)
        self.assertTrue(refreshed.data["staleProgress"])

    def test_pdf_page_bookmark_is_owner_scoped_and_range_checked(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/page-bookmarks/"
        created = self.client.post(endpoint, {"pageNumber": 7, "label": "Catatan"}, format="json")
        self.assertEqual(created.status_code, 201)
        listed = self.client.get(endpoint)
        self.assertEqual(len(listed.data["items"]), 1)
        self.assertEqual(listed.data["items"][0]["pageNumber"], 7)

        other = NexoraUser.objects.create(email="other-document-reader@example.test", status=NexoraUser.Status.ACTIVE)
        self.client.force_authenticate(user=other)
        deleted = self.client.delete(
            f"/api/v1/nexverse/reader/documents/page-bookmarks/{created.data['id']}/"
        )
        self.assertEqual(deleted.status_code, 404)

    def test_pdf_page_bookmark_creation_is_idempotent_per_page(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/page-bookmarks/"
        first = self.client.post(endpoint, {"pageNumber": 7}, format="json")
        second = self.client.post(endpoint, {"pageNumber": 7, "label": "Bab penting"}, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(second.data["label"], "Bab penting")
        self.assertEqual(NexverseDocumentPageBookmark.objects.filter(
            user=self.user, document=self.document, page_number=7
        ).count(), 1)

    def test_pdf_page_bookmark_rejects_page_outside_document(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/page-bookmarks/"
        response = self.client.post(endpoint, {"pageNumber": 13}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_pdf_page_bookmark_list_excludes_pages_outside_updated_metadata(self):
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/page-bookmarks/"
        self.client.post(endpoint, {"pageNumber": 7}, format="json")
        self.client.post(endpoint, {"pageNumber": 11}, format="json")
        self.document.processing_metadata = {"format": "PDF", "title": "Published edition", "pageCount": 8}
        self.document.save(update_fields=("processing_metadata", "updated_at"))

        listed = self.client.get(endpoint)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["pageNumber"] for item in listed.data["items"]], [7])
        self.assertEqual(listed.data["totalPages"], 8)

    def test_pdf_page_progress_denied_without_full_document_entitlement(self):
        self.chapter.is_free_preview = False
        self.chapter.save(update_fields=("is_free_preview", "updated_at"))
        self.client.force_authenticate(user=self.user)
        endpoint = f"/api/v1/nexverse/reader/documents/{self.document.id}/progress/"
        response = self.client.put(endpoint, {"currentPage": 3}, format="json")
        self.assertEqual(response.status_code, 403)


class NexversePublishedSourceApprovalTests(APITestCase):
    def test_approval_marks_only_a_clean_ready_manuscript_as_published_source(self):
        user = NexoraUser.objects.create(
            email="publisher@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        NexverseModerator.objects.create(
            user=user,
            role=NexverseModerator.Role.PUBLISHER,
            is_active=True,
        )
        author = NexverseAuthor.objects.create(
            user=user,
            slug="publisher-author",
            pen_name="Publisher Author",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="approval-document-work",
            title="Approval Document Work",
            review_status=NexverseWork.ReviewStatus.SUBMITTED,
        )
        NexverseChapter.objects.create(
            work=work,
            chapter_number=1,
            slug="approval-chapter",
            title="Approval Chapter",
            content="Approved text.",
        )
        source = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="approved.pdf",
            content_type="application/pdf",
            expected_size_bytes=2048,
            uploaded_size_bytes=2048,
            storage_path="nexverse/publisher-author/approved.pdf",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            expires_at=timezone.now() + timedelta(days=30),
        )
        unscanned = NexverseUploadSession.objects.create(
            work=work,
            owner=user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="unscanned.pdf",
            content_type="application/pdf",
            expected_size_bytes=2048,
            uploaded_size_bytes=2048,
            storage_path="nexverse/publisher-author/unscanned.pdf",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED,
            expires_at=timezone.now() + timedelta(days=30),
        )
        self.client.force_authenticate(user=user)
        response = self.client.post(
            f"/api/v1/nexverse/moderation/works/{work.id}/decision/",
            {"decision": "approve", "note": "Reviewed", "publishDocument": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        source.refresh_from_db()
        unscanned.refresh_from_db()
        self.assertTrue(source.is_published_source)
        self.assertFalse(unscanned.is_published_source)


class NexverseModeratorDocumentPreviewTests(APITestCase):
    @patch("apps.nexverse.moderation_api.FirebaseProviderRegistry")
    def test_active_reviewer_can_preview_clean_source_before_decision(self, registry):
        user = NexoraUser.objects.create(
            email="reviewer-document@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        NexverseModerator.objects.create(
            user=user,
            role=NexverseModerator.Role.REVIEWER,
            is_active=True,
        )
        author = NexverseAuthor.objects.create(
            user=NexoraUser.objects.create(
                email="source-author@example.test",
                status=NexoraUser.Status.ACTIVE,
            ),
            slug="source-author",
            pen_name="Source Author",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="source-review-work",
            title="Source Review Work",
            review_status=NexverseWork.ReviewStatus.SUBMITTED,
        )
        NexverseUploadSession.objects.create(
            work=work,
            owner=author.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="review.pdf",
            content_type="application/pdf",
            expected_size_bytes=1024,
            uploaded_size_bytes=1024,
            storage_path="nexverse/source-author/review.pdf",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            expires_at=timezone.now() + timedelta(days=10),
        )
        storage = registry.return_value.storage.return_value
        storage.create_access_reference.return_value = StorageAccessReference(
            reference=ObjectReference(namespace="nexverse", key="source-author/review.pdf"),
            expires_at=timezone.now() + timedelta(minutes=5),
            url="https://storage.example.test/moderator-preview",
        )
        self.client.force_authenticate(user=user)
        response = self.client.get(
            f"/api/v1/nexverse/moderation/works/{work.id}/document-preview/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["url"], "https://storage.example.test/moderator-preview")
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_approval_cannot_publish_document_without_clean_source(self):
        user = NexoraUser.objects.create(
            email="publisher-no-source@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        NexverseModerator.objects.create(user=user, role=NexverseModerator.Role.PUBLISHER)
        author = NexverseAuthor.objects.create(
            user=NexoraUser.objects.create(
                email="no-source-author@example.test",
                status=NexoraUser.Status.ACTIVE,
            ),
            slug="no-source-author",
            pen_name="No Source Author",
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="no-source-work",
            title="No Source Work",
            review_status=NexverseWork.ReviewStatus.SUBMITTED,
        )
        chapter = NexverseChapter.objects.create(
            work=work,
            chapter_number=1,
            slug="no-source-chapter",
            title="Chapter",
            content="Text",
        )
        self.client.force_authenticate(user=user)
        response = self.client.post(
            f"/api/v1/nexverse/moderation/works/{work.id}/decision/",
            {"decision": "approve", "note": "Reviewed", "publishDocument": True},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        work.refresh_from_db()
        chapter.refresh_from_db()
        self.assertEqual(work.review_status, NexverseWork.ReviewStatus.SUBMITTED)
        self.assertEqual(chapter.status, NexverseChapter.Status.DRAFT)


class NexverseOCRReadinessCommandTests(SimpleTestCase):
    @patch("apps.nexverse.management.commands.check_nexverse_ocr.importlib.import_module")
    def test_ocr_readiness_reports_required_languages(self, import_module):
        from types import SimpleNamespace

        import_module.side_effect = [
            object(),
            SimpleNamespace(
                get_tesseract_version=lambda: "5.4.0",
                get_languages=lambda config="": ["eng", "ind", "osd"],
            ),
        ]
        output = StringIO()
        call_command("check_nexverse_ocr", "--json", stdout=output)

        report = json.loads(output.getvalue())
        self.assertTrue(report["ready"])
        self.assertEqual(report["configuredLanguages"], ["eng", "ind"])
        self.assertEqual(report["missingLanguages"], [])

    @patch.dict("os.environ", {"NEXVERSE_OCR_LANG": "eng+ind+deu"})
    @patch("apps.nexverse.management.commands.check_nexverse_ocr.importlib.import_module")
    def test_ocr_readiness_fails_when_language_pack_is_missing(self, import_module):
        from types import SimpleNamespace

        import_module.side_effect = [
            object(),
            SimpleNamespace(
                get_tesseract_version=lambda: "5.4.0",
                get_languages=lambda config="": ["eng", "ind", "osd"],
            ),
        ]
        output = StringIO()
        with self.assertRaises(CommandError):
            call_command("check_nexverse_ocr", "--json", stdout=output)

        report = json.loads(output.getvalue())
        self.assertFalse(report["ready"])
        self.assertEqual(report["missingLanguages"], ["deu"])

    @patch("apps.nexverse.management.commands.check_nexverse_ocr.importlib.import_module")
    def test_ocr_readiness_fails_closed_when_tesseract_is_unavailable(self, import_module):
        from types import SimpleNamespace

        import_module.side_effect = [object(), SimpleNamespace(
            get_tesseract_version=lambda: (_ for _ in ()).throw(FileNotFoundError())
        )]
        output = StringIO()
        with self.assertRaises(CommandError):
            call_command("check_nexverse_ocr", "--json", stdout=output)

        report = json.loads(output.getvalue())
        self.assertFalse(report["ready"])
        self.assertFalse(report["tesseractAvailable"])


class NexverseReaderPositionBookmarkTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="reader-bookmark@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="reader-bookmark-author",
            pen_name="Reader Bookmark Author",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="reader-bookmark-work",
            title="Reader Bookmark Work",
            status=NexverseWork.Status.PUBLISHED,
            review_status=NexverseWork.ReviewStatus.APPROVED,
            visibility=NexverseWork.Visibility.PUBLIC,
        )
        self.free_chapter = NexverseChapter.objects.create(
            work=self.work,
            chapter_number=1,
            slug="free-chapter",
            title="Free Chapter",
            content="0123456789" * 20,
            is_free_preview=True,
            status=NexverseChapter.Status.PUBLISHED,
        )
        self.paid_chapter = NexverseChapter.objects.create(
            work=self.work,
            chapter_number=2,
            slug="paid-chapter",
            title="Paid Chapter",
            content="Private premium chapter body.",
            is_free_preview=False,
            status=NexverseChapter.Status.PUBLISHED,
        )
        self.client.force_authenticate(user=self.user)
        self.endpoint = "/api/v1/nexverse/reader/position-bookmarks/"

    def test_reader_can_save_list_and_delete_a_position_bookmark(self):
        created = self.client.post(
            self.endpoint,
            {"chapterId": str(self.free_chapter.id), "positionChars": 42, "label": "Kutipan penting"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        item_id = created.data["id"]

        listed = self.client.get(self.endpoint)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["items"]), 1)
        self.assertEqual(listed.data["items"][0]["positionChars"], 42)
        self.assertEqual(listed.data["items"][0]["label"], "Kutipan penting")

        deleted = self.client.delete(self.endpoint + item_id + "/")
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(NexverseReadingBookmark.objects.filter(pk=item_id).exists())

    def test_reader_cannot_bookmark_unentitled_paid_chapter(self):
        response = self.client.post(
            self.endpoint,
            {"chapterId": str(self.paid_chapter.id), "positionChars": 4},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(NexverseReadingBookmark.objects.exists())

    def test_reader_bookmark_rejects_position_beyond_chapter_length(self):
        response = self.client.post(
            self.endpoint,
            {"chapterId": str(self.free_chapter.id), "positionChars": 9999},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_reader_cannot_delete_another_accounts_bookmark(self):
        bookmark = NexverseReadingBookmark.objects.create(
            user=self.user,
            work=self.work,
            chapter=self.free_chapter,
            position_chars=8,
        )
        other = NexoraUser.objects.create(
            email="reader-bookmark-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=other)
        response = self.client.delete(self.endpoint + str(bookmark.id) + "/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(NexverseReadingBookmark.objects.filter(pk=bookmark.id).exists())



class NexverseDocumentPageNumberParsingTests(SimpleTestCase):
    def test_accepts_integer_and_digit_string(self):
        self.assertEqual(_parse_document_page_number(12), 12)
        self.assertEqual(_parse_document_page_number(" 12 "), 12)

    def test_rejects_boolean_float_and_non_digit_strings(self):
        for value in (True, False, 12.0, 12.5, "12.0", "1e2", "", None):
            with self.subTest(value=value):
                self.assertIsNone(_parse_document_page_number(value))
