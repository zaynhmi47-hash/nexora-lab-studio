from __future__ import annotations

from datetime import timedelta
import logging
import threading
import uuid

from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry

from .asset_processing import AssetValidationError, inspect_asset
from .malware_scanner import MalwareDetected, scan_upload_bytes
from .assets import NexverseUploadSession
from .models import NexverseAssetProcessingJob


logger = logging.getLogger(__name__)


def refresh_nexverse_job_lease(job_id, claim_token):
    """Extend a live claim only while its fencing token still owns the job."""
    now = timezone.now()
    return NexverseAssetProcessingJob.objects.filter(
        pk=job_id,
        status=NexverseAssetProcessingJob.Status.PROCESSING,
        claim_token=claim_token,
    ).update(locked_at=now, updated_at=now) == 1


def _start_lease_heartbeat(job_id, claim_token, lease_minutes):
    """Keep long-running storage/inspection work from being reclaimed prematurely."""
    stop_event = threading.Event()
    interval = max(1, min(60, (lease_minutes * 60) // 3))

    def heartbeat():
        close_old_connections()
        try:
            while not stop_event.wait(interval):
                try:
                    if not refresh_nexverse_job_lease(job_id, claim_token):
                        logger.warning("Nexverse asset worker lost lease for job %s", job_id)
                        return
                except Exception:
                    logger.exception("Could not refresh Nexverse asset worker lease for job %s", job_id)
        finally:
            close_old_connections()

    thread = threading.Thread(target=heartbeat, name=f"nexverse-lease-{job_id}", daemon=True)
    thread.start()
    return stop_event, thread


def process_pending_nexverse_asset_jobs(*, limit=20, max_attempts=5, lease_minutes=15):
    """Process a bounded batch of durable asset jobs; invoke from a separate worker process."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    lease_minutes = max(1, min(int(lease_minutes), 120))
    completed = 0

    for _ in range(limit):
        now = timezone.now()
        with transaction.atomic():
            job = (
                NexverseAssetProcessingJob.objects.select_for_update(skip_locked=True)
                .select_related("session")
                .filter(
                    Q(status=NexverseAssetProcessingJob.Status.QUEUED, available_at__lte=now)
                    | Q(
                        status=NexverseAssetProcessingJob.Status.PROCESSING,
                        locked_at__lt=now - timedelta(minutes=lease_minutes),
                    ),
                    deleted_at__isnull=True,
                    session__deleted_at__isnull=True,
                )
                .order_by("available_at", "created_at")
                .first()
            )
            if job is None:
                break
            claim_token = uuid.uuid4()
            job.status = NexverseAssetProcessingJob.Status.PROCESSING
            job.attempts += 1
            job.locked_at = now
            job.claim_token = claim_token
            job.last_error = ""
            job.save(update_fields=("status", "attempts", "locked_at", "claim_token", "last_error", "updated_at"))
            session = job.session
            if session.status != NexverseUploadSession.Status.PROCESSING:
                job.status = NexverseAssetProcessingJob.Status.FAILED
                job.locked_at = None
                job.claim_token = None
                job.last_error = "Upload session is no longer in processing state."
                job.save(update_fields=("status", "locked_at", "claim_token", "last_error", "updated_at"))
                continue

        # Fence the visible scanning state too: an expired worker must not
        # overwrite a newer claim's clean/infected verdict.
        with transaction.atomic():
            current_claim = NexverseAssetProcessingJob.objects.select_for_update().filter(
                pk=job.pk,
                status=NexverseAssetProcessingJob.Status.PROCESSING,
                claim_token=claim_token,
            ).first()
            if current_claim is None:
                continue
            NexverseUploadSession.objects.filter(
                pk=session.pk,
                status=NexverseUploadSession.Status.PROCESSING,
            ).update(
                malware_scan_status=NexverseUploadSession.MalwareScanStatus.SCANNING,
                malware_scanned_at=None,
                malware_scan_engine="",
            )
        stop_heartbeat, heartbeat_thread = _start_lease_heartbeat(
            job.pk, claim_token, lease_minutes
        )
        scan_engine = ""
        scan_completed_at = None
        try:
            reference = ObjectReference(
                namespace="nexverse",
                key=session.storage_path.removeprefix("nexverse/"),
            )
            data = FirebaseProviderRegistry().storage().download(reference)
            if len(data) != session.expected_size_bytes:
                raise AssetValidationError(
                    "Downloaded object size does not match the verified upload session."
                )
            scan_engine = scan_upload_bytes(data)
            scan_completed_at = timezone.now()
            metadata = inspect_asset(
                data,
                asset_type=session.asset_type,
                content_type=session.content_type,
                filename=session.original_filename,
            )
        except MalwareDetected as exc:
            now = timezone.now()
            message = str(exc)[:500]
            with transaction.atomic():
                claimed = NexverseAssetProcessingJob.objects.filter(
                    pk=job.pk,
                    status=NexverseAssetProcessingJob.Status.PROCESSING,
                    claim_token=claim_token,
                ).update(
                    status=NexverseAssetProcessingJob.Status.FAILED,
                    locked_at=None,
                    claim_token=None,
                    last_error="Malware detected; upload rejected.",
                    updated_at=now,
                )
                if claimed:
                    NexverseUploadSession.objects.filter(pk=session.pk).update(
                        status=NexverseUploadSession.Status.REJECTED,
                        malware_scan_status="infected",
                        malware_scanned_at=now,
                        malware_scan_engine="clamav",
                        processing_error=message,
                        updated_at=now,
                    )
        except AssetValidationError as exc:
            message = str(exc)[:500]
            now = timezone.now()
            with transaction.atomic():
                claimed = NexverseAssetProcessingJob.objects.filter(
                    pk=job.pk,
                    status=NexverseAssetProcessingJob.Status.PROCESSING,
                    claim_token=claim_token,
                ).update(
                    status=NexverseAssetProcessingJob.Status.FAILED,
                    locked_at=None,
                    claim_token=None,
                    last_error=message,
                    updated_at=now,
                )
                if claimed:
                    NexverseUploadSession.objects.filter(pk=session.pk).update(
                        status=NexverseUploadSession.Status.REJECTED,
                        malware_scan_status="clean" if scan_engine else "pending",
                        malware_scanned_at=scan_completed_at,
                        malware_scan_engine=scan_engine,
                        processing_error=message,
                        updated_at=now,
                    )
        except Exception as exc:
            message = (str(exc) or "Processing service is temporarily unavailable.")[:500]
            retry_at = timezone.now() + timedelta(
                seconds=min(3600, 30 * (2 ** (job.attempts - 1)))
            )
            exhausted = job.attempts >= max_attempts
            with transaction.atomic():
                claimed = NexverseAssetProcessingJob.objects.filter(
                    pk=job.pk,
                    status=NexverseAssetProcessingJob.Status.PROCESSING,
                    claim_token=claim_token,
                ).update(
                    status=(
                        NexverseAssetProcessingJob.Status.FAILED
                        if exhausted else NexverseAssetProcessingJob.Status.QUEUED
                    ),
                    locked_at=None,
                    claim_token=None,
                    available_at=retry_at,
                    last_error=message,
                    updated_at=timezone.now(),
                )
                if claimed:
                    session_updates = {
                        "malware_scan_status": "clean" if scan_engine else "pending",
                        "malware_scanned_at": scan_completed_at,
                        "malware_scan_engine": scan_engine,
                        "updated_at": timezone.now(),
                    }
                    if exhausted:
                        session_updates.update({
                            "status": NexverseUploadSession.Status.FAILED,
                            "processing_error": "Processing failed after repeated attempts. Retry from Upload Center.",
                        })
                    NexverseUploadSession.objects.filter(pk=session.pk).update(**session_updates)
        else:
            now = timezone.now()
            with transaction.atomic():
                claimed = NexverseAssetProcessingJob.objects.filter(
                    pk=job.pk,
                    status=NexverseAssetProcessingJob.Status.PROCESSING,
                    claim_token=claim_token,
                ).update(
                    status=NexverseAssetProcessingJob.Status.COMPLETED,
                    completed_at=now,
                    locked_at=None,
                    claim_token=None,
                    last_error="",
                    updated_at=now,
                )
                if claimed:
                    NexverseUploadSession.objects.filter(pk=session.pk).update(
                        status=NexverseUploadSession.Status.READY,
                        malware_scan_status="clean",
                        malware_scanned_at=scan_completed_at,
                        malware_scan_engine=scan_engine,
                        processing_metadata=metadata,
                        processing_error="",
                        processed_at=now,
                        updated_at=now,
                    )
                    completed += 1
        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)

    return completed
