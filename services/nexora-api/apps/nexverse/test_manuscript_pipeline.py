from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .assets import NexverseUploadSession
from .manuscript_extraction_worker import process_pending_nexverse_manuscript_extractions
from .models import NexverseAuthor, NexverseChapter, NexverseWork
from .processing_jobs import NexverseManuscriptExtractionJob


class NexverseManuscriptPipelineTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="pipeline@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        author = NexverseAuthor.objects.create(
            user=self.user,
            slug="pipeline-author",
            pen_name="Pipeline",
        )
        self.work = NexverseWork.objects.create(
            author=author,
            slug="pipeline-work",
            title="Pipeline Work",
        )
        self.data = b"BAB 1\nAwal cerita.\n\nBAB 2\nLanjutan cerita."
        self.session = NexverseUploadSession.objects.create(
            work=self.work,
            owner=self.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            original_filename="manuscript.txt",
            content_type="text/plain",
            expected_size_bytes=len(self.data),
            uploaded_size_bytes=len(self.data),
            storage_path="nexverse/pipeline/uploads/manuscript.txt",
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            expires_at=timezone.now() + timedelta(minutes=10),
            uploaded_at=timezone.now(),
            processing_metadata={"format": "TXT"},
        )
        self.client.force_authenticate(user=self.user)
        self.endpoint = f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"

    def run_extraction(self, result_registry, worker_registry, isolated_extractor):
        worker_storage = worker_registry.return_value.storage.return_value
        worker_storage.download.return_value = self.data
        isolated_extractor.return_value = [
            {"title": "BAB 1", "content": "Awal cerita."},
            {"title": "BAB 2", "content": "Lanjutan cerita."},
        ]
        queued = self.client.post(self.endpoint, data={}, format="json")
        self.assertEqual(queued.status_code, 202, queued.data)
        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 1)
        job = NexverseManuscriptExtractionJob.objects.get(session=self.session)
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.COMPLETED)
        stored_result = worker_storage.upload.call_args.args[0].content.getvalue()
        result_registry.return_value.storage.return_value.download.return_value = stored_result
        return self.client.get(self.endpoint)

    @patch("apps.nexverse.manuscript_extraction_worker._extract_in_isolated_process")
    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    @patch("apps.nexverse.manuscript_pipeline.FirebaseProviderRegistry")
    def test_extracts_txt_sections_as_reviewable_proposals(
        self, result_registry, worker_registry, isolated_extractor
    ):
        response = self.run_extraction(result_registry, worker_registry, isolated_extractor)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["totalChapters"], 2)
        self.assertEqual(response.data["proposals"][0]["title"], "BAB 1")
        self.assertIn("Awal cerita", response.data["proposals"][0]["content"])
        self.assertEqual(self.work.chapters.count(), 0)

    @patch("apps.nexverse.manuscript_extraction_worker._extract_in_isolated_process")
    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    @patch("apps.nexverse.manuscript_pipeline.FirebaseProviderRegistry")
    def test_creator_explicitly_imports_chapters_as_drafts_idempotently(
        self, result_registry, worker_registry, isolated_extractor
    ):
        extracted = self.run_extraction(result_registry, worker_registry, isolated_extractor)
        proposals = [
            {"title": item["title"], "content": item["content"]}
            for item in extracted.data["proposals"]
        ]
        url = f"/api/v1/nexverse/creator/uploads/{self.session.id}/chapters/"
        response = self.client.post(url, {"chapters": proposals}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.work.chapters.count(), 2)
        self.assertTrue(
            all(ch.status == NexverseChapter.Status.DRAFT for ch in self.work.chapters.all())
        )

        repeated = self.client.post(url, {"chapters": proposals}, format="json")
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.data["alreadyImported"])
        self.assertEqual(self.work.chapters.count(), 2)

    def test_another_user_cannot_extract_private_manuscript(self):
        other = NexoraUser.objects.create(
            email="intruder-pipeline@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.client.force_authenticate(user=other)
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 404)

    def test_manuscript_extraction_is_blocked_until_malware_scan_is_clean(self):
        self.session.malware_scan_status = NexverseUploadSession.MalwareScanStatus.PENDING
        self.session.save(update_fields=("malware_scan_status", "updated_at"))
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 404)
