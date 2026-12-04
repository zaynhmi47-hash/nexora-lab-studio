from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .assets import NexverseUploadSession
from .manuscript_extraction_worker import process_pending_nexverse_manuscript_extractions
from .processing_jobs import NexverseManuscriptExtractionJob
from .models import NexverseAuthor, NexverseChapter, NexverseWork


class NexverseManuscriptPipelineTests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(email="pipeline@example.test", status=NexoraUser.Status.ACTIVE)
        author = NexverseAuthor.objects.create(user=self.user, slug="pipeline-author", pen_name="Pipeline")
        self.work = NexverseWork.objects.create(author=author, slug="pipeline-work", title="Pipeline Work")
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

    def test_extract_endpoint_queues_durable_job_for_review(self):
        response = self.client.post(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/",
            data={},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(response.data["status"], "queued")
        self.assertEqual(
            NexverseManuscriptExtractionJob.objects.filter(session=self.session).count(),
            1,
        )
        status_response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"
        )
        self.assertEqual(status_response.status_code, 202)
        self.assertEqual(status_response.data["status"], "queued")
        self.assertEqual(self.work.chapters.count(), 0)

    @patch("apps.nexverse.manuscript_extraction_worker.FirebaseProviderRegistry")
    def test_worker_stores_proposals_and_creator_imports_only_after_review(self, registry):
        extract_url = f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"
        queued = self.client.post(extract_url, data={}, format="json")
        self.assertEqual(queued.status_code, 202)

        storage = registry.return_value.storage.return_value
        storage.download.return_value = self.data
        job = NexverseManuscriptExtractionJob.objects.get(session=self.session)
        self.assertEqual(process_pending_nexverse_manuscript_extractions(limit=1), 1)
        job.refresh_from_db()
        self.assertEqual(job.status, NexverseManuscriptExtractionJob.Status.COMPLETED)
        upload_request = storage.upload.call_args.args[0]
        stored_result = upload_request.content.getvalue()

        # The API view has its own imported provider registry; mock that
        # boundary separately from the worker's storage adapter.
        with patch("apps.nexverse.manuscript_pipeline.FirebaseProviderRegistry") as api_registry:
            api_registry.return_value.storage.return_value.download.return_value = stored_result
            extracted = self.client.get(extract_url)
        self.assertEqual(extracted.status_code, 200, extracted.data)
        self.assertEqual(extracted.data["totalChapters"], 2)
        self.assertEqual(extracted.data["proposals"][0]["title"], "BAB 1")
        self.assertEqual(self.work.chapters.count(), 0)

        proposals = [
            {"title": item["title"], "content": item["content"]}
            for item in extracted.data["proposals"]
        ]
        import_url = f"/api/v1/nexverse/creator/uploads/{self.session.id}/chapters/"
        imported = self.client.post(import_url, {"chapters": proposals}, format="json")
        self.assertEqual(imported.status_code, 201, imported.data)
        self.assertEqual(self.work.chapters.count(), 2)
        self.assertTrue(
            all(ch.status == NexverseChapter.Status.DRAFT for ch in self.work.chapters.all())
        )

    def test_another_user_cannot_extract_private_manuscript(self):
        other = NexoraUser.objects.create(email="intruder-pipeline@example.test", status=NexoraUser.Status.ACTIVE)
        self.client.force_authenticate(user=other)
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"
        )
        self.assertEqual(response.status_code, 404)

    def test_manuscript_extraction_is_blocked_until_malware_scan_is_clean(self):
        self.session.malware_scan_status = NexverseUploadSession.MalwareScanStatus.PENDING
        self.session.save(update_fields=("malware_scan_status", "updated_at"))
        response = self.client.get(
            f"/api/v1/nexverse/creator/uploads/{self.session.id}/extract/"
        )
        self.assertEqual(response.status_code, 404)
