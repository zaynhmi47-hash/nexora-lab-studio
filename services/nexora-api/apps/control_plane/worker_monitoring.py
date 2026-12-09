from __future__ import annotations

import os
import socket
from contextlib import contextmanager
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import ControlPlaneWorkerHeartbeat


# These are command entrypoints present in this repository. A heartbeat is written
# only when the corresponding command actually starts executing.
MONITORED_COMPONENTS = (
    {"id": "nexverse-asset-worker", "application": "nexverse", "name": "Nexverse asset worker", "type": "worker"},
    {"id": "nexverse-manuscript-worker", "application": "nexverse", "name": "Nexverse manuscript worker", "type": "worker"},
    {"id": "day-date-moment-media-worker", "application": "day-date", "name": "Moment media worker", "type": "worker"},
    {"id": "day-date-moment-moderation-worker", "application": "day-date", "name": "Moment moderation worker", "type": "worker"},
    {"id": "day-date-push-delivery-task", "application": "day-date", "name": "Push delivery task", "type": "scheduler"},
    {"id": "day-date-reminder-task", "application": "day-date", "name": "Date reminder task", "type": "scheduler"},
    {"id": "control-plane-incident-escalation-task", "application": "nexora-office", "name": "Security incident escalation task", "type": "scheduler"},
    {"id": "control-plane-incident-push-delivery-task", "application": "nexora-office", "name": "Security incident push delivery task", "type": "scheduler"},
)

RUNNING_STALE_AFTER = timedelta(minutes=30)


def _instance_id() -> str:
    configured = os.environ.get("NEXORA_WORKER_INSTANCE_ID", "").strip()
    return (configured or socket.gethostname() or "default")[:100]


@contextmanager
def track_worker_execution(*, component_id: str):
    """Persist execution evidence; this is not a long-lived process liveness probe."""
    component = next((item for item in MONITORED_COMPONENTS if item["id"] == component_id), None)
    if component is None:
        raise ValueError("Unknown Control Plane worker component.")

    now = timezone.now()
    instance_id = _instance_id()
    with transaction.atomic():
        heartbeat, _ = ControlPlaneWorkerHeartbeat.objects.get_or_create(
            component_id=component_id,
            instance_id=instance_id,
            defaults={
                "application": component["application"],
                "name": component["name"],
                "component_type": component["type"],
                "status": ControlPlaneWorkerHeartbeat.Status.RUNNING,
                "last_started_at": now,
                "run_count": 0,
            },
        )
        heartbeat = ControlPlaneWorkerHeartbeat.objects.select_for_update().get(pk=heartbeat.pk)
        heartbeat.application = component["application"]
        heartbeat.name = component["name"]
        heartbeat.component_type = component["type"]
        heartbeat.status = ControlPlaneWorkerHeartbeat.Status.RUNNING
        heartbeat.last_started_at = now
        heartbeat.last_finished_at = None
        heartbeat.last_error_type = ""
        heartbeat.run_count = F("run_count") + 1
        heartbeat.save(update_fields=[
            "application", "name", "component_type", "status",
            "last_started_at", "last_finished_at", "last_error_type", "run_count",
        ])

    try:
        yield
    except Exception as exc:
        ControlPlaneWorkerHeartbeat.objects.filter(pk=heartbeat.pk).update(
            status=ControlPlaneWorkerHeartbeat.Status.FAILED,
            last_finished_at=timezone.now(),
            last_error_type=exc.__class__.__name__[:64],
        )
        raise
    else:
        finished_at = timezone.now()
        ControlPlaneWorkerHeartbeat.objects.filter(pk=heartbeat.pk).update(
            status=ControlPlaneWorkerHeartbeat.Status.SUCCEEDED,
            last_finished_at=finished_at,
            last_success_at=finished_at,
            last_error_type="",
        )


def collect_worker_execution_snapshot(*, checked_at=None):
    now = checked_at or timezone.now()
    rows = ControlPlaneWorkerHeartbeat.objects.all().order_by("component_id", "-last_started_at")
    by_component = {}
    for row in rows:
        by_component.setdefault(row.component_id, []).append(row)

    components = []
    for definition in MONITORED_COMPONENTS:
        instances = []
        for row in by_component.get(definition["id"], []):
            stale_running = (
                row.status == ControlPlaneWorkerHeartbeat.Status.RUNNING
                and row.last_started_at < now - RUNNING_STALE_AFTER
            )
            instances.append({
                "status": "stale_running" if stale_running else row.status,
                "last_started_at": row.last_started_at.isoformat(),
                "last_finished_at": row.last_finished_at.isoformat() if row.last_finished_at else None,
                "last_success_at": row.last_success_at.isoformat() if row.last_success_at else None,
                "run_count": row.run_count,
                "last_error_type": row.last_error_type or None,
            })
        components.append({
            "id": definition["id"],
            "application": definition["application"],
            "name": definition["name"],
            "component_type": definition["type"],
            "status": (
                "never_seen" if not instances
                else "degraded" if any(item["status"] in {"failed", "stale_running"} for item in instances)
                else "running" if any(item["status"] == "running" for item in instances)
                else "healthy"
            ),
            "instances": instances,
        })

    degraded = sum(item["status"] in {"degraded", "never_seen"} for item in components)
    return {
        "checked_at": now.isoformat(),
        "status": "degraded" if degraded else "healthy",
        "summary": {
            "components_monitored": len(components),
            "components_seen": sum(bool(item["instances"]) for item in components),
            "components_never_seen": sum(item["status"] == "never_seen" for item in components),
            "components_degraded": sum(item["status"] == "degraded" for item in components),
        },
        "components": components,
        "limitations": [
            "Heartbeat merekam eksekusi command, bukan bukti proses worker tetap hidup di antara dua batch.",
            "Tidak ada jadwal deployment terverifikasi di repository; keterlambatan atau missed schedule belum dapat dipastikan.",
            "Komponen berstatus never_seen berarti belum pernah mengirim heartbeat pada database ini, bukan bukti deployment gagal.",
            "Status running yang melewati 30 menit ditandai stale_running; proses yang memang berjalan lama perlu ditinjau.",
        ],
    }
