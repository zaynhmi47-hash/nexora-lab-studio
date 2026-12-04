from unittest.mock import patch

from django.test import TestCase, TransactionTestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from apps.dating_social_professional.models import (
    DatingMoment,
    DatingMomentMediaCleanupJob,
    DatingMomentMediaJob,
    DatingMomentModerationJob,
    DatingProfile,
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

    @patch("apps.dating_social_professional.moments_api.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.moments_api.DatingMomentModerationJob.objects.create")
    def test_failed_moment_database_commit_queues_uploaded_object_cleanup(self, moderation_create, registry):
        from datetime import date

        DatingProfile.objects.create(
            user=self.user,
            display_name="Moment Owner",
            birth_date=date(1995, 5, 10),
        )
        moderation_create.side_effect = RuntimeError("moderation queue unavailable")
        upload = SimpleUploadedFile(
            "moment.jpg",
            b"\xff\xd8\xff" + b"test-image-payload",
            content_type="image/jpeg",
        )
        client = APIClient(raise_request_exception=False)
        client.force_authenticate(user=self.user)

        response = client.post(
            "/api/v1/dating/moments/",
            {"caption": "Upload that must be cleaned up", "file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 500)
        registry.return_value.storage.return_value.upload.assert_called_once()
        self.assertFalse(
            DatingMoment.objects.filter(
                author=self.user,
                caption="Upload that must be cleaned up",
            ).exists()
        )
        cleanup = DatingMomentMediaCleanupJob.objects.get(
            object_namespace="dating/moments",
        )
        self.assertEqual(cleanup.status, DatingMomentMediaCleanupJob.Status.PENDING)
        self.assertTrue(cleanup.object_key.startswith(f"{self.user.id}/"))
        self.assertIsNotNone(cleanup.source_moment_id)
        registry.return_value.storage.return_value.delete.assert_not_called()

    @patch("apps.dating_social_professional.moments_api.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.moments_api.DatingMomentMediaCleanupJob.objects.get_or_create")
    @patch("apps.dating_social_professional.moments_api.DatingMomentModerationJob.objects.create")
    def test_failed_cleanup_outbox_insert_uses_synchronous_storage_fallback(
        self, moderation_create, cleanup_get_or_create, registry
    ):
        from datetime import date

        DatingProfile.objects.create(
            user=self.user,
            display_name="Moment Owner",
            birth_date=date(1995, 5, 10),
        )
        moderation_create.side_effect = RuntimeError("moderation queue unavailable")
        cleanup_get_or_create.side_effect = RuntimeError("cleanup outbox unavailable")
        upload = SimpleUploadedFile(
            "moment.jpg",
            b"\\xff\\xd8\\xff" + b"test-image-payload",
            content_type="image/jpeg",
        )
        client = APIClient(raise_request_exception=False)
        client.force_authenticate(user=self.user)

        response = client.post(
            "/api/v1/dating/moments/",
            {"caption": "Fallback cleanup upload", "file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 500)
        registry.return_value.storage.return_value.upload.assert_called_once()
        registry.return_value.storage.return_value.delete.assert_called_once()
        self.assertFalse(
            DatingMoment.objects.filter(
                author=self.user,
                caption="Fallback cleanup upload",
            ).exists()
        )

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


    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_marks_job_failed_after_attempt_limit(self, registry):
        job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/permanent-failure.jpg",
            attempts=7,
        )
        registry.return_value.storage.return_value.delete.side_effect = RuntimeError("permanent storage failure")

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        self.assertEqual(process_pending_media_cleanup_jobs(limit=1, max_attempts=8), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.FAILED)
        self.assertEqual(job.attempts, 8)
        self.assertIsNone(job.locked_at)
        self.assertIn("permanent storage failure", job.last_error)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_reclaims_stale_processing_lease(self, registry):
        from datetime import timedelta
        from django.utils import timezone

        job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/stale-lease.jpg",
            status=DatingMomentMediaCleanupJob.Status.PROCESSING,
            attempts=2,
            locked_at=timezone.now() - timedelta(minutes=16),
        )

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        self.assertEqual(process_pending_media_cleanup_jobs(limit=1), 1)
        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.COMPLETED)
        self.assertEqual(job.attempts, 3)
        self.assertIsNone(job.locked_at)

    def test_operator_can_requeue_failed_cleanup_jobs_with_bounded_limit(self):
        from django.core.management import call_command
        from io import StringIO

        failed = [
            DatingMomentMediaCleanupJob.objects.create(
                source_moment_id=self.moment.id,
                object_namespace="dating/moments",
                object_key=f"user/failed-{index}.jpg",
                status=DatingMomentMediaCleanupJob.Status.FAILED,
                attempts=8,
                last_error="needs operator retry",
            )
            for index in range(3)
        ]

        output = StringIO()
        call_command("run_moment_media_worker", retry_failed_cleanup=True, limit=2, stdout=output)

        refreshed = [DatingMomentMediaCleanupJob.objects.get(pk=job.pk) for job in failed]
        self.assertEqual(
            sum(job.status == DatingMomentMediaCleanupJob.Status.PENDING for job in refreshed),
            2,
        )
        self.assertEqual(
            sum(job.status == DatingMomentMediaCleanupJob.Status.FAILED for job in refreshed),
            1,
        )
        for job in refreshed:
            if job.status == DatingMomentMediaCleanupJob.Status.PENDING:
                self.assertEqual(job.attempts, 0)
                self.assertEqual(job.last_error, "")
        self.assertIn("Requeued 2", output.getvalue())


    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_retries_after_storage_delete_succeeds_but_completion_is_not_recorded(self, registry):
        from datetime import timedelta
        from django.utils import timezone
        from unittest.mock import patch

        job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/delete-ack-lost.jpg",
        )
        storage = registry.return_value.storage.return_value

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        # Simulate a process losing its DB acknowledgement after storage accepted
        # the delete. The job remains leased and is reclaimed after lease expiry.
        with patch(
            "apps.dating_social_professional.worker._finish_if_lease_owned",
            return_value=0,
        ):
            self.assertEqual(process_pending_media_cleanup_jobs(limit=1), 0)

        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.PROCESSING)
        self.assertEqual(storage.delete.call_count, 1)

        DatingMomentMediaCleanupJob.objects.filter(pk=job.pk).update(
            locked_at=timezone.now() - timedelta(minutes=16),
        )
        self.assertEqual(process_pending_media_cleanup_jobs(limit=1), 1)

        job.refresh_from_db()
        self.assertEqual(storage.delete.call_count, 2)
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.COMPLETED)
        self.assertEqual(job.attempts, 2)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.worker.DatingMomentMediaProcessor.process")
    def test_deleted_moment_job_is_not_resurrected_after_worker_claim(self, process, registry):
        from django.utils import timezone
        from apps.dating_social_professional.worker import process_pending_media_jobs

        job = self.media_job
        moment = self.moment

        def delete_during_processing(_job):
            now = timezone.now()
            DatingMoment.objects.filter(pk=moment.pk).update(deleted_at=now)
            DatingMomentMediaJob.objects.filter(pk=job.pk).update(deleted_at=now)

        process.side_effect = delete_during_processing

        self.assertEqual(process_pending_media_jobs(limit=1), 0)
        job.refresh_from_db()
        moment.refresh_from_db()
        self.assertIsNotNone(job.deleted_at)
        self.assertIsNotNone(moment.deleted_at)
        self.assertNotEqual(job.status, DatingMomentMediaJob.Status.COMPLETED)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_does_not_overwrite_a_reclaimed_lease(self, registry):
        from django.utils import timezone

        job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/reclaimed-lease.jpg",
        )

        def reclaim_lease(_reference):
            DatingMomentMediaCleanupJob.objects.filter(pk=job.pk).update(
                locked_at=timezone.now(),
                attempts=2,
            )

        registry.return_value.storage.return_value.delete.side_effect = reclaim_lease

        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        self.assertEqual(process_pending_media_cleanup_jobs(limit=1), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaCleanupJob.Status.PROCESSING)
        self.assertEqual(job.attempts, 2)
        self.assertIsNotNone(job.locked_at)
        self.assertIsNone(job.completed_at)


    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.worker.DatingMomentMediaProcessor.process")
    def test_thumbnail_worker_only_claims_queued_or_expired_processing_jobs(self, process, registry):
        from apps.dating_social_professional.worker import process_pending_media_jobs

        DatingMomentMediaJob.objects.filter(pk=self.media_job.pk).update(
            status=DatingMomentMediaJob.Status.COMPLETED,
        )
        failed_moment = self._create_second_moment("failed-thumbnail-queue@example.test")
        failed_job = DatingMomentMediaJob.objects.create(
            moment=failed_moment,
            status=DatingMomentMediaJob.Status.FAILED,
        )
        queued_moment = self._create_second_moment("queued-thumbnail-queue@example.test")
        queued_job = DatingMomentMediaJob.objects.create(moment=queued_moment)

        self.assertEqual(process_pending_media_jobs(limit=5), 1)
        process.assert_called_once()
        self.media_job.refresh_from_db()
        failed_job.refresh_from_db()
        queued_job.refresh_from_db()
        self.assertEqual(self.media_job.status, DatingMomentMediaJob.Status.COMPLETED)
        self.assertEqual(failed_job.status, DatingMomentMediaJob.Status.FAILED)
        self.assertEqual(queued_job.status, DatingMomentMediaJob.Status.COMPLETED)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    def test_cleanup_worker_does_not_claim_completed_or_failed_jobs(self, registry):
        from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs

        completed = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/already-completed.jpg",
            status=DatingMomentMediaCleanupJob.Status.COMPLETED,
        )
        failed = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/terminal-failure.jpg",
            status=DatingMomentMediaCleanupJob.Status.FAILED,
        )
        pending = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/pending-only.jpg",
        )

        self.assertEqual(process_pending_media_cleanup_jobs(limit=5), 1)
        storage = registry.return_value.storage.return_value
        storage.delete.assert_called_once()
        self.assertEqual(storage.delete.call_args.args[0].key, "user/pending-only.jpg")
        completed.refresh_from_db()
        failed.refresh_from_db()
        pending.refresh_from_db()
        self.assertEqual(completed.status, DatingMomentMediaCleanupJob.Status.COMPLETED)
        self.assertEqual(failed.status, DatingMomentMediaCleanupJob.Status.FAILED)
        self.assertEqual(pending.status, DatingMomentMediaCleanupJob.Status.COMPLETED)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.worker.DatingMomentMediaProcessor.process")
    def test_thumbnail_worker_marks_job_failed_after_attempt_limit(self, process, registry):
        from apps.dating_social_professional.worker import process_pending_media_jobs

        job = self.media_job
        DatingMomentMediaJob.objects.filter(pk=job.pk).update(attempts=4)
        process.side_effect = RuntimeError("thumbnail provider permanently unavailable")

        self.assertEqual(process_pending_media_jobs(limit=1, max_attempts=5), 0)
        job.refresh_from_db()
        self.assertEqual(job.status, DatingMomentMediaJob.Status.FAILED)
        self.assertEqual(job.attempts, 5)
        self.assertIsNone(job.locked_at)
        self.assertIn("thumbnail provider permanently unavailable", job.last_error)

    @patch("apps.dating_social_professional.worker.FirebaseProviderRegistry")
    @patch("apps.dating_social_professional.worker.DatingMomentMediaProcessor.process")
    def test_thumbnail_worker_retries_transient_failure_with_backoff(self, process, registry):
        from datetime import timedelta
        from django.utils import timezone
        from apps.dating_social_professional.worker import process_pending_media_jobs

        process.side_effect = RuntimeError("temporary thumbnail failure")
        started_at = timezone.now()

        self.assertEqual(process_pending_media_jobs(limit=1, max_attempts=5), 0)
        self.media_job.refresh_from_db()
        self.assertEqual(self.media_job.status, DatingMomentMediaJob.Status.QUEUED)
        self.assertEqual(self.media_job.attempts, 1)
        self.assertIsNone(self.media_job.locked_at)
        self.assertIn("temporary thumbnail failure", self.media_job.last_error)
        self.assertGreaterEqual(self.media_job.available_at, started_at + timedelta(seconds=29))

    def test_operator_can_requeue_failed_thumbnail_jobs_with_bounded_limit(self):
        from django.core.management import call_command
        from io import StringIO
        from django.utils import timezone

        valid_moments = [
            self._create_second_moment(f"thumbnail-retry-{index}@example.test")
            for index in range(2)
        ]
        failed = [
            DatingMomentMediaJob.objects.create(
                moment=moment,
                status=DatingMomentMediaJob.Status.FAILED,
                attempts=5,
                last_error="needs operator retry",
                locked_at=timezone.now(),
            )
            for moment in valid_moments
        ]
        deleted_moment = self._create_second_moment("deleted-thumbnail-retry@example.test")
        deleted_job = DatingMomentMediaJob.objects.create(
            moment=deleted_moment,
            status=DatingMomentMediaJob.Status.FAILED,
            attempts=5,
            last_error="deleted content",
        )
        DatingMoment.objects.filter(pk=deleted_moment.pk).update(deleted_at=timezone.now())

        output = StringIO()
        call_command("run_moment_media_worker", retry_failed_thumbnails=True, limit=1, stdout=output)

        refreshed = [DatingMomentMediaJob.objects.get(pk=job.pk) for job in failed]
        self.assertEqual(
            sum(job.status == DatingMomentMediaJob.Status.QUEUED for job in refreshed),
            1,
        )
        self.assertEqual(
            sum(job.status == DatingMomentMediaJob.Status.FAILED for job in refreshed),
            1,
        )
        requeued = next(job for job in refreshed if job.status == DatingMomentMediaJob.Status.QUEUED)
        self.assertEqual(requeued.attempts, 0)
        self.assertEqual(requeued.last_error, "")
        self.assertIsNone(requeued.locked_at)
        deleted_job.refresh_from_db()
        self.assertEqual(deleted_job.status, DatingMomentMediaJob.Status.FAILED)
        self.assertIn("Requeued 1 failed thumbnail", output.getvalue())

    def test_status_command_excludes_soft_deleted_jobs_from_all_counts(self):
        from django.core.management import call_command
        from django.utils import timezone
        from io import StringIO

        now = timezone.now()
        DatingMomentMediaJob.objects.filter(pk=self.media_job.pk).update(
            status=DatingMomentMediaJob.Status.COMPLETED,
            completed_at=now,
        )
        deleted_thumbnail = DatingMomentMediaJob.objects.create(
            moment=self._create_second_moment("deleted-thumbnail-status@example.test"),
            status=DatingMomentMediaJob.Status.FAILED,
        )
        DatingMomentMediaJob.objects.filter(pk=deleted_thumbnail.pk).update(
            deleted_at=now,
        )
        deleted_parent = self._create_second_moment("deleted-parent-status@example.test")
        DatingMomentMediaJob.objects.create(
            moment=deleted_parent,
            status=DatingMomentMediaJob.Status.FAILED,
        )
        DatingMoment.objects.filter(pk=deleted_parent.pk).update(deleted_at=now)
        DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/active-failed-status.jpg",
            status=DatingMomentMediaCleanupJob.Status.FAILED,
        )
        deleted_cleanup = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/deleted-status.jpg",
            status=DatingMomentMediaCleanupJob.Status.FAILED,
        )
        DatingMomentMediaCleanupJob.objects.filter(pk=deleted_cleanup.pk).update(
            deleted_at=now,
        )

        output = StringIO()
        call_command("run_moment_media_worker", status=True, stdout=output)
        report = output.getvalue()

        self.assertIn("thumbnail: queued=0, processing=0, completed=1, failed=0", report)
        self.assertIn("cleanup: pending=0, processing=0, completed=0, failed=1", report)

    def _create_second_moment(self, email):
        user = NexoraUser.objects.create(
            email=email,
            status=NexoraUser.Status.ACTIVE,
        )
        return DatingMoment.objects.create(
            author=user,
            caption="Second Moment for queue status",
            storage_key="user/second-status.jpg",
            media_type=DatingMoment.MediaType.IMAGE,
        )

    def test_status_command_reports_both_queues_and_overdue_jobs(self):
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone
        from io import StringIO

        DatingMomentMediaJob.objects.filter(pk=self.media_job.pk).update(
            status=DatingMomentMediaJob.Status.QUEUED,
            available_at=timezone.now() - timedelta(minutes=1),
        )
        DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/status-pending.jpg",
            status=DatingMomentMediaCleanupJob.Status.PENDING,
            available_at=timezone.now() - timedelta(minutes=1),
        )
        DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/status-failed.jpg",
            status=DatingMomentMediaCleanupJob.Status.FAILED,
        )

        output = StringIO()
        call_command("run_moment_media_worker", status=True, stdout=output)
        report = output.getvalue()

        self.assertIn("thumbnail:", report)
        self.assertIn("cleanup:", report)
        self.assertIn("ready=1", report)
        self.assertIn("failed=1", report)


class DatingMomentMediaCleanupConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="moment-cleanup-concurrency@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.moment = DatingMoment.objects.create(
            author=self.user,
            caption="Concurrent cleanup",
            storage_key="user/concurrent-original.jpg",
            media_type=DatingMoment.MediaType.IMAGE,
        )
        self.job = DatingMomentMediaCleanupJob.objects.create(
            source_moment_id=self.moment.id,
            object_namespace="dating/moments",
            object_key="user/concurrent-original.jpg",
        )

    def test_delete_waits_for_thumbnail_write_and_queues_both_objects(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from io import BytesIO
        from django.db import close_old_connections
        from PIL import Image
        from rest_framework.test import APIClient
        from unittest.mock import patch

        media_job = DatingMomentMediaJob.objects.create(moment=self.moment)
        image_bytes = BytesIO()
        Image.new("RGB", (32, 32), "white").save(image_bytes, format="PNG")
        source_bytes = image_bytes.getvalue()
        upload_started = threading.Event()
        allow_upload_to_finish = threading.Event()
        delete_started = threading.Event()

        def upload_and_pause(_request):
            upload_started.set()
            if not allow_upload_to_finish.wait(timeout=10):
                raise TimeoutError("test did not release thumbnail upload")

        def run_processor():
            close_old_connections()
            try:
                from apps.dating_social_professional.media_processing import DatingMomentMediaProcessor
                storage = type("StorageStub", (), {
                    "download": lambda _self, _reference: source_bytes,
                    "upload": lambda _self, request: upload_and_pause(request),
                })()
                DatingMomentMediaProcessor(storage).process(media_job)
            finally:
                close_old_connections()

        def run_delete():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(user=NexoraUser.objects.get(pk=self.user.pk))
                delete_started.set()
                return client.delete(f"/api/v1/dating/moments/?moment_id={self.moment.pk}")
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            processor = pool.submit(run_processor)
            self.assertTrue(upload_started.wait(timeout=5), "thumbnail worker did not reach storage upload")
            deletion = pool.submit(run_delete)
            self.assertTrue(delete_started.wait(timeout=5), "delete request did not start")
            allow_upload_to_finish.set()
            processor.result(timeout=10)
            response = deletion.result(timeout=10)

        self.assertEqual(response.status_code, 200)
        self.moment.refresh_from_db()
        media_job.refresh_from_db()
        self.assertIsNotNone(self.moment.deleted_at)
        self.assertIsNotNone(media_job.deleted_at)
        self.assertTrue(self.moment.thumbnail_key)
        cleanup_objects = set(
            DatingMomentMediaCleanupJob.objects.filter(source_moment_id=self.moment.pk)
            .values_list("object_namespace", "object_key")
        )
        self.assertIn(("dating/moments", "user/concurrent-original.jpg"), cleanup_objects)
        self.assertIn(("dating/moment-thumbnails", self.moment.thumbnail_key), cleanup_objects)

    def test_second_worker_skips_job_while_first_worker_holds_active_lease(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections
        from unittest.mock import patch

        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow_delete(_reference):
            calls.append(threading.current_thread().name)
            started.set()
            if not release.wait(timeout=10):
                raise TimeoutError("test did not release storage operation")

        def run_worker():
            close_old_connections()
            try:
                from apps.dating_social_professional.worker import process_pending_media_cleanup_jobs
                return process_pending_media_cleanup_jobs(limit=1)
            finally:
                close_old_connections()

        with patch("apps.dating_social_professional.worker.FirebaseProviderRegistry") as registry:
            registry.return_value.storage.return_value.delete.side_effect = slow_delete
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(run_worker)
                self.assertTrue(started.wait(timeout=5), "first worker did not claim the cleanup job")
                second_result = pool.submit(run_worker).result(timeout=5)
                self.assertEqual(second_result, 0)
                release.set()
                self.assertEqual(first.result(timeout=10), 1)

        self.job.refresh_from_db()
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.job.status, DatingMomentMediaCleanupJob.Status.COMPLETED)
        self.assertEqual(self.job.attempts, 1)
