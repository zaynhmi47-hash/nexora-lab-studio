from __future__ import annotations

from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import subprocess
import sys
import threading
import uuid

from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.storage.ports.object_storage import UploadRequest

from .assets import NexverseUploadSession
from .processing_jobs import NexverseManuscriptExtractionJob


logger = logging.getLogger(__name__)
RESULT_NAMESPACE = "nexverse/manuscript-extractions"
MAX_RESULT_BYTES = 8 * 1024 * 1024
EXTRACTION_PROCESS_TIMEOUT_SECONDS = 90
RESULT_RETENTION_DAYS = 30


def _extract_in_isolated_process(data, content_type, filename):
    project_root = Path(__file__).resolve().parents[2]
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "apps.nexverse.manuscript_extraction_process",
                content_type,
                filename,
            ],
            input=data,
            capture_output=True,
            timeout=EXTRACTION_PROCESS_TIMEOUT_SECONDS,
            check=False,
            cwd=project_root,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Manuscript parsing exceeded {EXTRACTION_PROCESS_TIMEOUT_SECONDS} seconds."
        ) from exc
    if completed.returncode == 2:
        raise ValueError(
            completed.stderr.decode("utf-8", errors="replace")[:500]
            or "Manuscript content could not be extracted."
        )
    if completed.returncode != 0:
        raise RuntimeError("Isolated manuscript parser exited unexpectedly.")
    if len(completed.stdout) > MAX_RESULT_BYTES:
        raise ValueError("Extraction output exceeds the 8 MiB result limit.")
    try:
        proposals = json.loads(completed.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Isolated manuscript parser returned an invalid response.") from exc
    if not isinstance(proposals, list) or not proposals:
        raise ValueError("No manuscript chapters could be extracted.")
    return proposals


def refresh_nexverse_extraction_lease(job_id, claim_token):
    now = timezone.now()
    return NexverseManuscriptExtractionJob.objects.filter(
        pk=job_id,
        status=NexverseManuscriptExtractionJob.Status.PROCESSING,
        claim_token=claim_token,
    ).update(locked_at=now, updated_at=now) == 1


def _start_heartbeat(job_id, claim_token, lease_minutes):
    stop = threading.Event()
    interval = max(1, min(60, (lease_minutes * 60) // 3))

    def beat():
        close_old_connections()
        try:
            while not stop.wait(interval):
                try:
                    if not refresh_nexverse_extraction_lease(job_id, claim_token):
                        return
                except Exception:
                    logger.exception("Nexverse extraction lease heartbeat failed for %s", job_id)
        finally:
            close_old_connections()

    thread = threading.Thread(target=beat, name=f"nexverse-extract-{job_id}", daemon=True)
    thread.start()
    return stop, thread


def process_pending_nexverse_manuscript_extractions(*, limit=5, max_attempts=3, lease_minutes=15):
    limit = max(1, min(int(limit), 100))
    max_attempts = max(1, min(int(max_attempts), 10))
    lease_minutes = max(1, min(int(lease_minutes), 120))
    completed = 0

    for _ in range(limit):
        now = timezone.now()
        with transaction.atomic():
            job = (
                NexverseManuscriptExtractionJob.objects.select_for_update(skip_locked=True)
                .select_related("session")
                .filter(
                    Q(status=NexverseManuscriptExtractionJob.Status.QUEUED, available_at__lte=now)
                    | (
                        Q(status=NexverseManuscriptExtractionJob.Status.PROCESSING)
                        & (Q(locked_at__isnull=True) | Q(locked_at__lt=now - timedelta(minutes=lease_minutes)))
                    ),
                    deleted_at__isnull=True,
                    session__deleted_at__isnull=True,
                    session__status=NexverseUploadSession.Status.READY,
                    session__malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
                    session__asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
                )
                .order_by("available_at", "created_at")
                .first()
            )
            if job is None:
                break
            if job.attempts >= max_attempts:
                job.status = NexverseManuscriptExtractionJob.Status.FAILED
                job.locked_at = None
                job.claim_token = None
                job.last_error = "Extraction stopped after repeated worker interruptions."
                job.save(update_fields=("status", "locked_at", "claim_token", "last_error", "updated_at"))
                continue
            claim_token = uuid.uuid4()
            job.status = NexverseManuscriptExtractionJob.Status.PROCESSING
            job.attempts += 1
            job.locked_at = now
            job.claim_token = claim_token
            job.last_error = ""
            job.save(update_fields=("status", "attempts", "locked_at", "claim_token", "last_error", "updated_at"))
            session = job.session

        stop, thread = _start_heartbeat(job.pk, claim_token, lease_minutes)
        result_reference = None
        try:
            storage = FirebaseProviderRegistry().storage()
            source_reference = ObjectReference(
                namespace="nexverse",
                key=session.storage_path.removeprefix("nexverse/"),
            )
            data = storage.download(source_reference)
            if len(data) != session.expected_size_bytes or len(data) > 50 * 1024 * 1024:
                raise ValueError("Ukuran manuskrip tidak cocok dengan sesi upload.")
            expected_digest = (session.processing_metadata or {}).get("sha256")
            if expected_digest and sha256(data).hexdigest() != expected_digest:
                raise ValueError("Checksum manuskrip berubah setelah validasi upload.")
            proposals = _extract_in_isolated_process(data, session.content_type, session.original_filename)
            result = {
                "assetId": str(session.id),
                "filename": session.original_filename,
                "format": "PDF" if session.content_type == "application/pdf" else "EPUB" if session.content_type == "application/epub+zip" else "TXT",
                "proposals": [
                    {"number": index + 1, **item, "characters": len(item["content"])}
                    for index, item in enumerate(proposals)
                ],
                "totalChapters": len(proposals),
            }
            encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if len(encoded) > MAX_RESULT_BYTES:
                raise ValueError("Hasil ekstraksi terlalu besar untuk ditinjau sekaligus. Pecah manuskrip menjadi beberapa berkas.")
            key = f"{job.pk}/{claim_token}.json"
            result_reference = ObjectReference(namespace=RESULT_NAMESPACE, key=key)
            storage.upload(UploadRequest(
                reference=result_reference,
                content=BytesIO(encoded),
                content_type="application/json",
                metadata={"purpose": "nexverse-manuscript-extraction", "session_id": str(session.pk)},
            ))
        except ValueError as exc:
            now = timezone.now()
            NexverseManuscriptExtractionJob.objects.filter(
                pk=job.pk,
                status=NexverseManuscriptExtractionJob.Status.PROCESSING,
                claim_token=claim_token,
            ).update(
                status=NexverseManuscriptExtractionJob.Status.FAILED,
                locked_at=None,
                claim_token=None,
                last_error=str(exc)[:500],
                updated_at=now,
            )
        except Exception as exc:
            now = timezone.now()
            exhausted = job.attempts >= max_attempts
            NexverseManuscriptExtractionJob.objects.filter(
                pk=job.pk,
                status=NexverseManuscriptExtractionJob.Status.PROCESSING,
                claim_token=claim_token,
            ).update(
                status=NexverseManuscriptExtractionJob.Status.FAILED if exhausted else NexverseManuscriptExtractionJob.Status.QUEUED,
                locked_at=None,
                claim_token=None,
                available_at=now + timedelta(seconds=min(3600, 30 * (2 ** (job.attempts - 1)))),
                last_error=(str(exc) or "Extraction service unavailable.")[:500],
                updated_at=now,
            )
            logger.exception("Nexverse manuscript extraction failed for job %s", job.pk)
        else:
            now = timezone.now()
            with transaction.atomic():
                committed = NexverseManuscriptExtractionJob.objects.filter(
                    pk=job.pk,
                    status=NexverseManuscriptExtractionJob.Status.PROCESSING,
                    claim_token=claim_token,
                ).update(
                    status=NexverseManuscriptExtractionJob.Status.COMPLETED,
                    result_storage_key=result_reference.key,
                    result_bytes=len(encoded),
                    result_sha256=sha256(encoded).hexdigest(),
                    result_expires_at=now + timedelta(days=RESULT_RETENTION_DAYS),
                    completed_at=now,
                    locked_at=None,
                    claim_token=None,
                    last_error="",
                    updated_at=now,
                )
                if committed:
                    completed += 1
                elif result_reference is not None:
                    try:
                        FirebaseProviderRegistry().storage().delete(result_reference)
                    except Exception:
                        logger.exception("Could not clean stale manuscript extraction result for job %s", job.pk)
        finally:
            stop.set()
            thread.join(timeout=2)

    return completed
