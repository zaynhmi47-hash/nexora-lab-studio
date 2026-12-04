from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from apps.dating_social_professional.models import (
    DatingMoment,
    DatingMomentMediaCleanupJob,
    DatingMomentMediaJob,
)


class DatingMomentMediaCleanupTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="moment-cleanup@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.moment = DatingMoment.objects.create(
            author=self.user,
            caption="Delete media safely",
            storage_key="user/original.jpg",
            thumbnail_key="user/thumbnail.jpg",
            media_type=DatingMoment.MediaType.IMAGE,
        )
        self.media_job = DatingMomentMediaJob.objects.create(moment=self.moment)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_delete_atomically_queues_original_and_thumbnail_cleanup(self):
        response = self.client.delete(
            f"/api/v1/dating/moments/?moment_id={self.moment.id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["media_cleanup_queued"])
        self.moment.refresh_from_db()
        self.media_job.refresh_from_db()
        self.assertIsNotNone(self.moment.deleted_at)
        self.assertIsNotNone(self.media_job.deleted_at)
        self.assertEqual(
            DatingMomentMediaCleanupJob.objects.filter(
                source_moment_id=self.moment.id,
                status=DatingMomentMediaCleanupJob.Status.PENDING,
            ).count(),
            2,
        )

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_deletes_objects_and_marks_jobs_completed(self, registry):
        DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/original.jpg",
        )
        DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moment-thumbnails",
            object_key="user/thumbnail.jpg",
        )

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        self.assertEqual(process_pending_media_cleanup_jobs(limit=5), 2)
        self.assertEqual(registry.return_value.storage.return_value.delete.call_count, 2)
        self.assertEqual(
            DatingMomentMediaCleanupJob.objects.filter(
                status=DatingMomentMediaCleanupJob.Status.COMPLETED
            ).count(),
            2,
        )

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_retries_storage_failure(self, registry):
        job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/retry.jpg",
        )
        registry.return_value.storage.return_value.delete.side_effect = RuntimeError("storage unavailable")

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        self.assertEqual(process_pending_media_cleanup_jobs(limit=1), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.PENDING)
        self.assertEqual(job.attempts, 1)
        self.assertIn("storage unavailable", job.last_error)
        self.assertIsNotNone(job.available_at)
