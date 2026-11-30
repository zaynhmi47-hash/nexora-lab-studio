from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.health.models import MedicalRecordAttachment
from apps.health.services.attachments import complete_attachment_scan
from infrastructure.common.exceptions import InfrastructureError
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.security.clamav import (
    MalwareDetected,
    MalwareScannerUnavailable,
    scan_upload_bytes,
)

logger = logging.getLogger(__name__)


def _defer_retry(*, attachment, claim_token, error):
    delay_seconds = min(30 * (2 ** min(max(attachment.scan_attempts - 1, 0), 10)), 6 * 60 * 60)
    return MedicalRecordAttachment.objects.filter(
        pk=attachment.pk,
        scan_status=MedicalRecordAttachment.ScanStatus.SCANNING,
        scan_claim_token=claim_token,
    ).update(
        scan_status=MedicalRecordAttachment.ScanStatus.PENDING,
        scan_started_at=None,
        scan_claim_token=None,
        scan_next_attempt_at=timezone.now() + timedelta(seconds=delay_seconds),
        scan_last_error=(str(error) or "Scanner temporarily unavailable.")[:240],
        updated_at=timezone.now(),
    )


def process_pending_health_attachment_scans(*, limit=20, stale_after_minutes=15):
    """Scan a bounded batch; run from a private worker/management process."""
    limit = max(1, min(int(limit), 100))
    stale_after_minutes = max(5, min(int(stale_after_minutes), 120))
    completed = 0
    quarantined = 0
    retried = 0
    attempted_ids = set()

    for _ in range(limit):
        now = timezone.now()
        stale_before = now - timedelta(minutes=stale_after_minutes)
        with transaction.atomic():
            attachment = (
                MedicalRecordAttachment.objects.select_for_update(skip_locked=True)
                .select_related("profile", "record")
                .filter(deleted_at__isnull=True)
                .exclude(pk__in=attempted_ids)
                .filter(
                    Q(
                        scan_status=MedicalRecordAttachment.ScanStatus.PENDING,
                    ) & (
                        Q(scan_next_attempt_at__isnull=True)
                        | Q(scan_next_attempt_at__lte=now)
                    )
                    | Q(
                        scan_status=MedicalRecordAttachment.ScanStatus.SCANNING,
                        scan_started_at__lt=stale_before,
                    )
                )
                .order_by("created_at")
                .first()
            )
            if attachment is None:
                break
            attempted_ids.add(attachment.pk)
            claim_token = uuid4()
            attachment.scan_status = MedicalRecordAttachment.ScanStatus.SCANNING
            attachment.scan_started_at = now
            attachment.scan_attempts += 1
            attachment.scan_claim_token = claim_token
            attachment.scan_last_error = ""
            attachment.save(update_fields=(
                "scan_status", "scan_started_at", "scan_attempts",
                "scan_claim_token", "scan_last_error", "scan_next_attempt_at", "updated_at",
            ))

        reference = ObjectReference(
            namespace=attachment.storage_namespace,
            key=attachment.storage_key,
        )
        try:
            content = FirebaseProviderRegistry().storage().download(reference)
            if (
                len(content) != attachment.size_bytes
                or hashlib.sha256(content).hexdigest() != attachment.checksum_sha256
            ):
                scanned = complete_attachment_scan(
                    attachment_id=attachment.pk,
                    claim_token=claim_token,
                    scanner_name="integrity-check",
                    clean=False,
                    result_code="OBJECT_INTEGRITY_MISMATCH",
                )
                if scanned is not None:
                    quarantined += 1
                continue
            scan_upload_bytes(content)
        except MalwareDetected:
            scanned = complete_attachment_scan(
                attachment_id=attachment.pk,
                claim_token=claim_token,
                scanner_name="clamav",
                clean=False,
                result_code="MALWARE_DETECTED",
            )
            if scanned is not None:
                quarantined += 1
        except (MalwareScannerUnavailable, InfrastructureError) as exc:
            # Fail closed and retry later. Scanner/storage outages never mean clean.
            _defer_retry(attachment=attachment, claim_token=claim_token, error=exc)
            retried += 1
        except Exception as exc:
            logger.exception("Unexpected Health attachment scan failure for %s", attachment.pk)
            _defer_retry(attachment=attachment, claim_token=claim_token, error=exc)
            retried += 1
        else:
            scanned = complete_attachment_scan(
                attachment_id=attachment.pk,
                claim_token=claim_token,
                scanner_name="clamav",
                clean=True,
                result_code="CLEAN",
            )
            if scanned is not None:
                completed += 1

    return {"clean": completed, "quarantined": quarantined, "retried": retried}
