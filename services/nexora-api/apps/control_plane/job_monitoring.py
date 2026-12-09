from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.dating_social_professional.models import (
    DatingDatePlanReminder,
    DatingMomentMediaCleanupJob,
    DatingMomentMediaJob,
    DatingMomentModerationJob,
    DatingPushDeliveryOutbox,
)
from apps.nexverse.models import NexverseAssetProcessingJob, NexverseManuscriptExtractionJob


# This is an aggregation layer over existing domain-owned queues, not a new queue.
JOB_SOURCES = (
    {
        "id": "nexverse-asset-processing",
        "application": "nexverse",
        "name": "Asset validation",
        "model": NexverseAssetProcessingJob,
        "pending_status": "queued",
        "success_status": "completed",
        "cancelled_status": None,
        "stale_after_minutes": 15,
    },
    {
        "id": "nexverse-manuscript-extraction",
        "application": "nexverse",
        "name": "Manuscript extraction",
        "model": NexverseManuscriptExtractionJob,
        "pending_status": "queued",
        "success_status": "completed",
        "cancelled_status": None,
        "stale_after_minutes": 15,
    },
    {
        "id": "dating-moment-media",
        "application": "day-date",
        "name": "Moment media processing",
        "model": DatingMomentMediaJob,
        "pending_status": "queued",
        "success_status": "completed",
        "cancelled_status": None,
        "stale_after_minutes": 15,
    },
    {
        "id": "dating-moment-cleanup",
        "application": "day-date",
        "name": "Moment storage cleanup",
        "model": DatingMomentMediaCleanupJob,
        "pending_status": "pending",
        "success_status": "completed",
        "cancelled_status": None,
        "stale_after_minutes": 15,
    },
    {
        "id": "dating-moment-moderation",
        "application": "day-date",
        "name": "Moment moderation",
        "model": DatingMomentModerationJob,
        "pending_status": "queued",
        "success_status": "completed",
        "cancelled_status": None,
        "stale_after_minutes": 15,
    },
    {
        "id": "dating-push-delivery",
        "application": "day-date",
        "name": "Push notification delivery",
        "model": DatingPushDeliveryOutbox,
        "pending_status": "pending",
        "success_status": "sent",
        "cancelled_status": "cancelled",
        "stale_after_minutes": 5,
    },
    {
        "id": "dating-date-reminders",
        "application": "day-date",
        "name": "Date plan reminders",
        "model": DatingDatePlanReminder,
        "pending_status": "pending",
        "success_status": "sent",
        "cancelled_status": "cancelled",
        "stale_after_minutes": 5,
    },
)


def collect_job_monitoring_snapshot(*, checked_at=None, failure_limit=10):
    """Aggregate safe operational metadata from domain-owned durable job queues."""
    now = checked_at or timezone.now()
    failure_limit = max(1, min(int(failure_limit), 25))
    queues = []
    failures = []
    totals = {
        "queues_monitored": 0,
        "jobs_total": 0,
        "pending": 0,
        "processing": 0,
        "succeeded": 0,
        "failed": 0,
        "cancelled": 0,
        "retrying": 0,
        "stale_processing": 0,
        "overdue_pending": 0,
    }
    alerts = []

    for source in JOB_SOURCES:
        model = source["model"]
        queryset = model.objects.filter(deleted_at__isnull=True)
        pending_status = source["pending_status"]
        success_status = source["success_status"]
        cancelled_status = source["cancelled_status"]
        stale_before = now - timedelta(minutes=source["stale_after_minutes"])
        pending = queryset.filter(status=pending_status)
        processing = queryset.filter(status="processing")
        failed = queryset.filter(status="failed")
        succeeded = queryset.filter(status=success_status)
        cancelled = queryset.filter(status=cancelled_status) if cancelled_status else queryset.none()
        stale = processing.filter(Q(locked_at__isnull=True) | Q(locked_at__lt=stale_before))
        retrying = pending.filter(attempts__gt=0)
        overdue = pending.filter(available_at__lte=now - timedelta(minutes=15))

        counts = {
            "pending": pending.count(),
            "processing": processing.count(),
            "succeeded": succeeded.count(),
            "failed": failed.count(),
            "cancelled": cancelled.count(),
            "retrying": retrying.count(),
            "stale_processing": stale.count(),
            "overdue_pending": overdue.count(),
        }
        queue_total = sum(counts[key] for key in ("pending", "processing", "succeeded", "failed", "cancelled"))
        queues.append({
            "id": source["id"],
            "application": source["application"],
            "name": source["name"],
            "status": "degraded" if counts["failed"] or counts["stale_processing"] or counts["overdue_pending"] else "healthy",
            "stale_after_minutes": source["stale_after_minutes"],
            "counts": counts,
            "jobs_total": queue_total,
        })
        totals["queues_monitored"] += 1
        totals["jobs_total"] += queue_total
        for key, value in counts.items():
            totals[key] += value

        if counts["failed"]:
            alerts.append({
                "id": f"jobs-{source['id']}-failed",
                "severity": "warning",
                "source": "jobs",
                "title": f"{source['name']}: failed jobs",
                "message": f"{counts['failed']} job(s) are in a terminal failed state in {source['application']}.",
                "occurred_at": None,
            })
        if counts["stale_processing"]:
            alerts.append({
                "id": f"jobs-{source['id']}-stale",
                "severity": "warning",
                "source": "jobs",
                "title": f"{source['name']}: stale worker lease",
                "message": f"{counts['stale_processing']} job(s) have a processing lease older than {source['stale_after_minutes']} minutes or no lease timestamp.",
                "occurred_at": None,
            })
        if counts["overdue_pending"]:
            alerts.append({
                "id": f"jobs-{source['id']}-overdue",
                "severity": "warning",
                "source": "jobs",
                "title": f"{source['name']}: queue backlog",
                "message": f"{counts['overdue_pending']} pending job(s) have been eligible for at least 15 minutes.",
                "occurred_at": None,
            })

        for job in failed.order_by("-updated_at", "-id").values(
            "id", "attempts", "updated_at", "last_error"
        )[:failure_limit]:
            failures.append({
                "id": str(job["id"]),
                "queue_id": source["id"],
                "application": source["application"],
                "queue_name": source["name"],
                "attempts": job["attempts"],
                "failed_at": job["updated_at"].isoformat(),
                "error_present": bool(job["last_error"]),
            })

    failures.sort(key=lambda item: item["failed_at"], reverse=True)
    return {
        "checked_at": now.isoformat(),
        "status": "degraded" if alerts else "healthy",
        "summary": totals,
        "queues": queues,
        "recent_failures": failures[:failure_limit],
        "alerts": alerts,
        "limitations": [
            "Hanya antrean yang tercantum di registry monitoring ini yang dihitung; antrean domain lain belum otomatis terdaftar.",
            "Status berasal dari database aplikasi, bukan bukti bahwa worker sedang hidup atau scheduler berjalan.",
            "Pesan error, token fencing, payload, identitas pengguna, dan kunci objek tidak diekspos.",
            "Penghitungan dilakukan saat API dipanggil; belum ada streaming atau notifikasi push real-time.",
        ],
    }
