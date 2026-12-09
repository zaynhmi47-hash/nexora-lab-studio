"""Read-only Nexverse upload lifecycle metrics for Nexora Office.

This aggregates existing upload-session and processing-job records. It does not
create a second queue, expose user files, or inspect provider bearer credentials.
"""
from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from django.db.models import Count, F, Q
from django.utils import timezone

from apps.nexverse.assets import NexverseUploadSession
from .audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
from .nexverse_upload_recovery import upload_recovery_policy


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except (TypeError, ValueError, AttributeError):
        return False
    return True


def collect_nexverse_upload_snapshot(*, now=None, recent_limit=10) -> dict:
    now = now or timezone.now()
    sessions = NexverseUploadSession.objects.filter(deleted_at__isnull=True)
    grouped = {
        item["status"]: item["total"]
        for item in sessions.values("status").annotate(total=Count("id"))
    }
    counts = {
        value: grouped.get(value, 0)
        for value, _label in NexverseUploadSession.Status.choices
    }

    expired_but_open = sessions.filter(
        status=NexverseUploadSession.Status.CREATED,
        expires_at__lte=now,
    ).count()
    stale_verification = sessions.filter(
        status=NexverseUploadSession.Status.VERIFYING,
    ).filter(
        Q(completion_verification_started_at__isnull=True)
        | Q(completion_verification_started_at__lte=now - timedelta(minutes=10))
    ).count()
    stale_processing = sessions.filter(
        status=NexverseUploadSession.Status.PROCESSING,
        processing_job__locked_at__lte=now - timedelta(minutes=15),
    ).count()

    recent = sessions.filter(
        status__in=(
            NexverseUploadSession.Status.FAILED,
            NexverseUploadSession.Status.REJECTED,
            NexverseUploadSession.Status.EXPIRED,
        )
    ).order_by("-updated_at")[:recent_limit]

    resumable_sessions = sessions.filter(
        status=NexverseUploadSession.Status.CREATED,
        resumable_session_uri_encrypted__gt="",
    ).order_by("-updated_at")
    transfer_progress = []
    transfer_counts = {
        "in_progress": resumable_sessions.filter(
            resumable_offset_bytes__gt=0,
            resumable_offset_bytes__lt=F("expected_size_bytes"),
        ).count(),
        "awaiting_completion": resumable_sessions.filter(
            resumable_offset_bytes__gte=F("expected_size_bytes"),
        ).count(),
        "not_started": resumable_sessions.filter(resumable_offset_bytes=0).count(),
    }
    for item in resumable_sessions[:20]:
        expected = item.expected_size_bytes
        acknowledged = min(item.resumable_offset_bytes, expected)
        if item.resumable_offset_bytes >= expected:
            transfer_state = "awaiting_completion"
        elif item.resumable_offset_bytes > 0:
            transfer_state = "in_progress"
        else:
            transfer_state = "not_started"
        transfer_progress.append({
            "id": str(item.pk),
            "asset_type": item.asset_type,
            "acknowledged_bytes": acknowledged,
            "expected_bytes": expected,
            "progress_percent": round((acknowledged / expected) * 100, 1) if expected else None,
            "state": transfer_state,
            "progress_source": "provider_acknowledged_offset",
        })

    incidents = ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
    ).order_by("-occurred_at")[:20]
    incident_rows = [
        event for event in incidents
        if isinstance(event.metadata, dict)
        and isinstance(event.metadata.get("session_id"), str)
        and isinstance(event.metadata.get("failure_stage"), str)
        and isinstance(event.metadata.get("error_type"), str)
    ]
    incident_session_ids = set()
    for event in incident_rows:
        try:
            incident_session_ids.add(UUID(event.metadata["session_id"]))
        except (TypeError, ValueError, AttributeError):
            continue
    incident_sessions = {
        str(session.pk): session
        for session in sessions.filter(pk__in=incident_session_ids)
    }
    transfer_incidents = [
        {
            "id": str(event.id),
            "session_id": event.metadata["session_id"],
            "failure_stage": event.metadata["failure_stage"],
            "error_type": event.metadata["error_type"],
            "occurred_at": event.occurred_at.isoformat(),
            "correlation_id": event.correlation_id or None,
            "recovery_policy": upload_recovery_policy(
                session=incident_sessions.get(event.metadata["session_id"]),
                failure_stage=event.metadata["failure_stage"],
                now=now,
            ),
        }
        for event in incident_rows
        if _is_uuid(event.metadata["session_id"])
    ]

    failures = [
        {
            "id": str(item.pk),
            "status": item.status,
            "asset_type": item.asset_type,
            "occurred_at": item.updated_at.isoformat(),
            "error_present": bool(item.processing_error),
            "malware_scan_status": item.malware_scan_status,
        }
        for item in recent
    ]

    alerts = []
    if counts[NexverseUploadSession.Status.FAILED]:
        alerts.append({
            "id": "nexverse-upload-processing-failed",
            "severity": "warning",
            "title": "Pemrosesan aset gagal",
            "count": counts[NexverseUploadSession.Status.FAILED],
            "message": "Ada sesi upload dengan pemrosesan gagal. Detail error tidak ditampilkan.",
        })
    if expired_but_open:
        alerts.append({
            "id": "nexverse-upload-expired-open",
            "severity": "warning",
            "title": "Sesi upload melewati masa berlaku",
            "count": expired_but_open,
            "message": "Sesi masih berstatus created meskipun waktu kedaluwarsanya telah lewat.",
        })
    if stale_verification:
        alerts.append({
            "id": "nexverse-upload-stale-verification",
            "severity": "warning",
            "title": "Verifikasi upload tertahan",
            "count": stale_verification,
            "message": "Lease verifikasi melewati batas 10 menit dan perlu diperiksa.",
        })
    if stale_processing:
        alerts.append({
            "id": "nexverse-upload-stale-processing",
            "severity": "warning",
            "title": "Pemrosesan aset tidak memiliki lease terbaru",
            "count": stale_processing,
            "message": "Sesi processing memiliki lease job yang lebih lama dari 15 menit.",
        })

    return {
        "checked_at": now.isoformat(),
        "status": "degraded" if alerts else "healthy",
        "summary": {
            "sessions_total": sum(counts.values()),
            "created": counts[NexverseUploadSession.Status.CREATED],
            "verifying": counts[NexverseUploadSession.Status.VERIFYING],
            "uploaded": counts[NexverseUploadSession.Status.UPLOADED],
            "processing": counts[NexverseUploadSession.Status.PROCESSING],
            "ready": counts[NexverseUploadSession.Status.READY],
            "failed": counts[NexverseUploadSession.Status.FAILED],
            "rejected": counts[NexverseUploadSession.Status.REJECTED],
            "expired": counts[NexverseUploadSession.Status.EXPIRED],
            "expired_but_open": expired_but_open,
            "resumable_sessions": sum(transfer_counts.values()),
            "transfer_in_progress": transfer_counts["in_progress"],
            "transfer_awaiting_completion": transfer_counts["awaiting_completion"],
            "transfer_not_started": transfer_counts["not_started"],
            "processing_failures": counts[NexverseUploadSession.Status.FAILED],
            "transfer_incidents": len(transfer_incidents),
            "stale_verification": stale_verification,
            "stale_processing": stale_processing,
        },
        "transfer_progress": transfer_progress,
        "transfer_incidents": transfer_incidents,
        "recent_failures": failures,
        "alerts": alerts,
        "limitations": [
            "Metrik berasal dari status database, bukan probe jaringan atau Firebase Storage.",
            "Progress transfer hanya mencerminkan offset resumable yang diakui provider; fallback client-side tidak menghasilkan telemetri offset server.",
            "Sesi upload dan job pemrosesan adalah lifecycle berbeda; status READY tidak membuktikan publikasi.",
            "Persentase transfer hanya memakai offset provider yang terakhir tersimpan; dashboard tidak melakukan probe provider secara langsung.",
            "Sesi fallback Firebase client-side tanpa resumable provider session tidak memiliki byte progress yang dapat diverifikasi.",
            "Kegagalan transfer provider pada tahap start, status reconciliation, dan chunk transfer dicatat sebagai audit incident terstruktur; request validation dan konflik offset bukan insiden provider.",
            "Kegagalan pemrosesan aset dihitung terpisah dari transfer upload yang gagal atau belum selesai.",
            "Tidak ada retry, cancel, atau penghapusan otomatis yang dijalankan oleh dashboard ini.",
        ],
    }
