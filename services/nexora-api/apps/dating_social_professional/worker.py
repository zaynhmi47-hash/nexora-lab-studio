from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from .media_processing import DatingMomentMediaProcessor
from .models import DatingMomentMediaJob, DatingMomentMediaCleanupJob


def process_pending_media_jobs(*, limit=20, max_attempts=5):
    """Process a bounded batch of durable thumbnail jobs; safe to call from a worker scheduler."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    processor = DatingMomentMediaProcessor(FirebaseProviderRegistry().storage())
    completed = 0

    for _ in range(limit):
        with transaction.atomic():
            job = (
                DatingMomentMediaJob.objects.select_for_update(skip_locked=True)
                .filter(
                    Q(status=DatingMomentMediaJob.Status.QUEUED, available_at__lte=timezone.now())
                    | Q(status=DatingMomentMediaJob.Status.PROCESSING, locked_at__lt=timezone.now() - timedelta(minutes=15)),
                    deleted_at__isnull=True,
                    moment__deleted_at__isnull=True,
                )
                .order_by("available_at", "created_at")
                .first()
            )
            if job is None:
                break
            job.status = DatingMomentMediaJob.Status.PROCESSING
            job.attempts += 1
            job.locked_at = timezone.now()
            job.save(update_fields=["status", "attempts", "locked_at", "updated_at"])

        try:
            processor.process(job)
        except Exception as exc:
            job.refresh_from_db()
            job.locked_at = None
            job.last_error = str(exc)[:500]
            if job.attempts >= max_attempts:
                job.status = DatingMomentMediaJob.Status.FAILED
            else:
                job.status = DatingMomentMediaJob.Status.QUEUED
                job.available_at = timezone.now() + timedelta(seconds=min(3600, 30 * (2 ** (job.attempts - 1))))
            job.save(update_fields=["status", "locked_at", "last_error", "available_at", "updated_at"])
        else:
            job.status = DatingMomentMediaJob.Status.COMPLETED
            job.completed_at = timezone.now()
            job.locked_at = None
            job.last_error = ""
            job.save(update_fields=["status", "completed_at", "locked_at", "last_error", "updated_at"])
            completed += 1

    return completed


def process_pending_media_cleanup_jobs(*, limit=20, max_attempts=8):
    """Retry durable object deletion for soft-deleted Moments."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    storage = FirebaseProviderRegistry().storage()
    completed = 0

    for _ in range(limit):
        now = timezone.now()
        with transaction.atomic():
            job = (
                DatingMomentMediaCleanupJob.objects.select_for_update(skip_locked=True)
                .filter(
                    Q(status=DatingMomentMediaCleanupJob.Status.PENDING, available_at__lte=now)
                    | Q(status=DatingMomentMediaCleanupJob.Status.PROCESSING, locked_at__lt=now - timedelta(minutes=15)),
                    deleted_at__isnull=True,
                )
                .order_by("available_at", "created_at")
                .first()
            )
            if job is None:
                break
            job.status = DatingMomentMediaCleanupJob.Status.PROCESSING
            job.attempts += 1
            job.locked_at = now
            job.save(update_fields=["status", "attempts", "locked_at", "updated_at"])

        try:
            storage.delete(ObjectReference(namespace=job.object_namespace, key=job.object_key))
        except Exception as exc:
            job.refresh_from_db()
            job.locked_at = None
            job.last_error = str(exc)[:500]
            if job.attempts >= max_attempts:
                job.status = DatingMomentMediaCleanupJob.Status.FAILED
            else:
                job.status = DatingMomentMediaCleanupJob.Status.PENDING
                job.available_at = timezone.now() + timedelta(
                    seconds=min(6 * 60 * 60, 30 * (2 ** (job.attempts - 1)))
                )
            job.save(update_fields=["status", "locked_at", "last_error", "available_at", "updated_at"])
        else:
            job.status = DatingMomentMediaCleanupJob.Status.COMPLETED
            job.completed_at = timezone.now()
            job.locked_at = None
            job.last_error = ""
            job.save(update_fields=["status", "completed_at", "locked_at", "last_error", "updated_at"])
            completed += 1

    return completed


def retry_failed_media_cleanup_jobs(*, limit=100):
    """Requeue a bounded number of failed cleanup jobs for explicit operator recovery."""
    limit = max(1, min(int(limit), 500))
    now = timezone.now()
    retried = 0

    with transaction.atomic():
        jobs = list(
            DatingMomentMediaCleanupJob.objects.select_for_update(skip_locked=True)
            .filter(status=DatingMomentMediaCleanupJob.Status.FAILED, deleted_at__isnull=True)
            .order_by("updated_at", "created_at")[:limit]
        )
        for job in jobs:
            job.status = DatingMomentMediaCleanupJob.Status.PENDING
            job.attempts = 0
            job.available_at = now
            job.locked_at = None
            job.completed_at = None
            job.last_error = ""
            job.save(update_fields=[
                "status", "attempts", "available_at", "locked_at",
                "completed_at", "last_error", "updated_at",
            ])
            retried += 1

    return retried
