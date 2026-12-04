from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from .media_processing import DatingMomentMediaProcessor
from .models import DatingMomentMediaJob, DatingMomentMediaCleanupJob


def _finish_if_lease_owned(model, job_id, claimed_at, **fields):
    """Fence off stale workers after another worker has reclaimed the lease."""
    return model.objects.filter(
        pk=job_id,
        status=model.Status.PROCESSING,
        locked_at=claimed_at,
        deleted_at__isnull=True,
    ).update(**fields, updated_at=timezone.now())


def process_pending_media_jobs(*, limit=20, max_attempts=5):
    """Process a bounded batch of durable thumbnail jobs."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    processor = DatingMomentMediaProcessor(FirebaseProviderRegistry().storage())
    completed = 0

    for _ in range(limit):
        with transaction.atomic():
            claimed_at = timezone.now()
            job = (
                DatingMomentMediaJob.objects.select_for_update(skip_locked=True)
                .filter(
                    Q(status=DatingMomentMediaJob.Status.QUEUED, available_at__lte=claimed_at)
                    | Q(status=DatingMomentMediaJob.Status.PROCESSING, locked_at__lt=claimed_at - timedelta(minutes=15)),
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
            job.locked_at = claimed_at
            job.save(update_fields=["status", "attempts", "locked_at", "updated_at"])
            attempts = job.attempts
            job_id = job.pk

        try:
            processor.process(job)
        except Exception as exc:
            if attempts >= max_attempts:
                status = DatingMomentMediaJob.Status.FAILED
                available_at = job.available_at
            else:
                status = DatingMomentMediaJob.Status.QUEUED
                available_at = timezone.now() + timedelta(
                    seconds=min(3600, 30 * (2 ** (attempts - 1)))
                )
            _finish_if_lease_owned(
                DatingMomentMediaJob,
                job_id,
                claimed_at,
                status=status,
                locked_at=None,
                last_error=str(exc)[:500],
                available_at=available_at,
            )
        else:
            completed += _finish_if_lease_owned(
                DatingMomentMediaJob,
                job_id,
                claimed_at,
                status=DatingMomentMediaJob.Status.COMPLETED,
                completed_at=timezone.now(),
                locked_at=None,
                last_error="",
            )

    return completed



def retry_failed_media_jobs(*, limit=100):
    """Requeue a bounded number of failed thumbnail jobs for operator recovery."""
    limit = max(1, min(int(limit), 500))
    now = timezone.now()
    retried = 0

    with transaction.atomic():
        jobs = list(
            DatingMomentMediaJob.objects.select_for_update(skip_locked=True)
            .filter(
                status=DatingMomentMediaJob.Status.FAILED,
                deleted_at__isnull=True,
                moment__deleted_at__isnull=True,
            )
            .order_by("updated_at", "created_at")[:limit]
        )
        for job in jobs:
            job.status = DatingMomentMediaJob.Status.QUEUED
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


def process_pending_media_cleanup_jobs(*, limit=20, max_attempts=8):
    """Retry at-least-once object deletion; storage deletes must be idempotent."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    storage = FirebaseProviderRegistry().storage()
    completed = 0

    for _ in range(limit):
        with transaction.atomic():
            claimed_at = timezone.now()
            job = (
                DatingMomentMediaCleanupJob.objects.select_for_update(skip_locked=True)
                .filter(
                    Q(status=DatingMomentMediaCleanupJob.Status.PENDING, available_at__lte=claimed_at)
                    | Q(status=DatingMomentMediaCleanupJob.Status.PROCESSING, locked_at__lt=claimed_at - timedelta(minutes=15)),
                    deleted_at__isnull=True,
                )
                .order_by("available_at", "created_at")
                .first()
            )
            if job is None:
                break
            job.status = DatingMomentMediaCleanupJob.Status.PROCESSING
            job.attempts += 1
            job.locked_at = claimed_at
            job.save(update_fields=["status", "attempts", "locked_at", "updated_at"])
            attempts = job.attempts
            job_id = job.pk
            reference = ObjectReference(namespace=job.object_namespace, key=job.object_key)

        try:
            storage.delete(reference)
        except Exception as exc:
            if attempts >= max_attempts:
                status = DatingMomentMediaCleanupJob.Status.FAILED
                available_at = job.available_at
            else:
                status = DatingMomentMediaCleanupJob.Status.PENDING
                available_at = timezone.now() + timedelta(
                    seconds=min(6 * 60 * 60, 30 * (2 ** (attempts - 1)))
                )
            _finish_if_lease_owned(
                DatingMomentMediaCleanupJob,
                job_id,
                claimed_at,
                status=status,
                locked_at=None,
                last_error=str(exc)[:500],
                available_at=available_at,
            )
        else:
            completed += _finish_if_lease_owned(
                DatingMomentMediaCleanupJob,
                job_id,
                claimed_at,
                status=DatingMomentMediaCleanupJob.Status.COMPLETED,
                completed_at=timezone.now(),
                locked_at=None,
                last_error="",
            )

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
