from __future__ import annotations

import os
from datetime import timedelta

from django.utils import timezone

from .models import ControlPlaneWorkerHeartbeat


SCHEDULED_COMPONENTS = (
    {
        "id": "day-date-push-delivery-task",
        "application": "day-date",
        "name": "Push delivery task",
        "interval_env": "NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS",
    },
    {
        "id": "day-date-reminder-task",
        "application": "day-date",
        "name": "Date reminder task",
        "interval_env": "NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS",
    },
    {
        "id": "control-plane-incident-escalation-task",
        "application": "nexora-office",
        "name": "Security incident escalation task",
        "interval_env": "NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS",
    },
    {
        "id": "control-plane-incident-push-delivery-task",
        "application": "nexora-office",
        "name": "Security incident push delivery task",
        "interval_env": "NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS",
    },
)


def _positive_int_env(name: str):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None, "missing"
    try:
        value = int(raw)
    except ValueError:
        return None, "invalid"
    if value < 1:
        return None, "invalid"
    return value, None


def collect_schedule_reliability_snapshot(*, checked_at=None):
    now = checked_at or timezone.now()
    grace_seconds, grace_error = _positive_int_env("NEXORA_SCHEDULE_GRACE_SECONDS")
    if grace_error == "missing":
        grace_seconds = 60

    component_ids = [item["id"] for item in SCHEDULED_COMPONENTS]
    latest_rows = {}
    for row in ControlPlaneWorkerHeartbeat.objects.filter(
        component_id__in=component_ids
    ).order_by("component_id", "-last_started_at"):
        latest_rows.setdefault(row.component_id, row)

    schedules = []
    for definition in SCHEDULED_COMPONENTS:
        interval, interval_error = _positive_int_env(definition["interval_env"])
        row = latest_rows.get(definition["id"])
        if interval_error == "invalid" or grace_error == "invalid":
            status = "invalid_config"
        elif interval is None:
            status = "unconfigured"
        elif row is None:
            status = "awaiting_first_run"
        else:
            last_started = row.last_started_at
            next_due = last_started + timedelta(seconds=interval)
            allowed_until = next_due + timedelta(seconds=grace_seconds)
            if now > allowed_until:
                status = "overdue"
            elif row.status == ControlPlaneWorkerHeartbeat.Status.FAILED:
                status = "failed"
            else:
                status = "on_schedule"

        next_due_at = (
            row.last_started_at + timedelta(seconds=interval)
            if row is not None and interval is not None else None
        )
        late_by = (
            max(0, int((now - next_due_at).total_seconds()) - grace_seconds)
            if next_due_at is not None else None
        )
        schedules.append({
            "id": definition["id"],
            "application": definition["application"],
            "name": definition["name"],
            "status": status,
            "interval_seconds": interval,
            "grace_seconds": grace_seconds if grace_error != "invalid" else None,
            "last_started_at": row.last_started_at.isoformat() if row else None,
            "last_finished_at": row.last_finished_at.isoformat() if row and row.last_finished_at else None,
            "last_success_at": row.last_success_at.isoformat() if row and row.last_success_at else None,
            "last_execution_status": row.status if row else None,
            "next_due_at": next_due_at.isoformat() if next_due_at else None,
            "late_by_seconds": late_by,
            "configuration": {
                "interval": "valid" if interval is not None else interval_error,
                "grace": "default" if grace_error == "missing" else "valid" if grace_error is None else grace_error,
            },
        })

    unhealthy = sum(
        item["status"] in {"overdue", "failed", "invalid_config"}
        for item in schedules
    )
    configured = sum(item["status"] not in {"unconfigured", "invalid_config"} for item in schedules)
    return {
        "checked_at": now.isoformat(),
        "status": (
            "degraded" if unhealthy
            else "awaiting_first_run" if any(item["status"] == "awaiting_first_run" for item in schedules)
            else "unconfigured" if configured == 0
            else "healthy"
        ),
        "summary": {
            "schedules_monitored": len(schedules),
            "configured": configured,
            "unconfigured": sum(item["status"] == "unconfigured" for item in schedules),
            "overdue": sum(item["status"] == "overdue" for item in schedules),
            "failed": sum(item["status"] == "failed" for item in schedules),
            "invalid_config": sum(item["status"] == "invalid_config" for item in schedules),
        },
        "schedules": schedules,
        "limitations": [
            "Interval harus disamakan dengan konfigurasi cron atau scheduler deployment yang sebenarnya.",
            "Deteksi keterlambatan baru aktif setelah interval diisi dan setidaknya satu eksekusi tercatat.",
            "Sistem tidak membuat, menjalankan, atau mengubah jadwal scheduler deployment.",
            "Keterlambatan dihitung dari waktu mulai eksekusi terakhir, bukan bukti bahwa scheduler process sedang hidup.",
        ],
    }
