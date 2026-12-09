"""Read-only Nexverse upload lifecycle metrics for Nexora Office.

This aggregates existing upload-session and processing-job records. It does not
create a second queue, expose user files, or inspect provider bearer credentials.
"""
from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.nexverse.assets import NexverseUploadSession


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
            "stale_verification": stale_verification,
            "stale_processing": stale_processing,
        },
        "recent_failures": failures,
        "alerts": alerts,
        "limitations": [
            "Metrik berasal dari status database, bukan probe jaringan atau Firebase Storage.",
            "Progress transfer hanya mencerminkan offset resumable yang diakui provider; fallback client-side tidak menghasilkan telemetri offset server.",
            "Sesi upload dan job pemrosesan adalah lifecycle berbeda; status READY tidak membuktikan publikasi.",
            "Tidak ada retry, cancel, atau penghapusan otomatis yang dijalankan oleh dashboard ini.",
        ],
    }
