from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.control_plane.models import (
    ControlPlanePrincipal,
    ControlPlaneRole,
    ControlPlaneWorkerHeartbeat,
)
from apps.control_plane.worker_monitoring import (
    collect_worker_execution_snapshot,
    track_worker_execution,
)
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_worker_execution_context_records_success_and_failure(monkeypatch):
    from apps.control_plane import worker_monitoring

    monkeypatch.setattr(worker_monitoring, "_instance_id", lambda: "test-instance")
    with track_worker_execution(component_id="nexverse-asset-worker"):
        pass

    heartbeat = ControlPlaneWorkerHeartbeat.objects.get(
        component_id="nexverse-asset-worker",
        instance_id="test-instance",
    )
    assert heartbeat.status == ControlPlaneWorkerHeartbeat.Status.SUCCEEDED
    assert heartbeat.run_count == 1
    assert heartbeat.last_success_at is not None

    with pytest.raises(RuntimeError):
        with track_worker_execution(component_id="nexverse-asset-worker"):
            raise RuntimeError("private internal detail")

    heartbeat.refresh_from_db()
    assert heartbeat.status == ControlPlaneWorkerHeartbeat.Status.FAILED
    assert heartbeat.last_error_type == "RuntimeError"
    assert heartbeat.run_count == 2


@pytest.mark.django_db
def test_worker_snapshot_marks_never_seen_and_stale_running():
    now = timezone.now()
    ControlPlaneWorkerHeartbeat.objects.create(
        component_id="nexverse-asset-worker",
        instance_id="internal-host-name",
        application="nexverse",
        name="Nexverse asset worker",
        component_type=ControlPlaneWorkerHeartbeat.ComponentType.WORKER,
        status=ControlPlaneWorkerHeartbeat.Status.RUNNING,
        last_started_at=now - timedelta(minutes=45),
        run_count=3,
    )

    snapshot = collect_worker_execution_snapshot(checked_at=now)
    components = {item["id"]: item for item in snapshot["components"]}
    assert components["nexverse-asset-worker"]["status"] == "degraded"
    assert components["nexverse-asset-worker"]["instances"][0]["status"] == "stale_running"
    assert components["nexverse-manuscript-worker"]["status"] == "never_seen"
    assert "internal-host-name" not in str(snapshot)


@pytest.mark.django_db
def test_jobs_endpoint_includes_permission_gated_worker_monitoring():
    user = NexoraUser.objects.create(
        email="worker-monitor@example.com",
        display_name="Worker Monitor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/jobs/")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["worker_monitoring"]["summary"]["components_monitored"] == 6
    assert len(payload["worker_monitoring"]["components"]) == 6
    assert payload["worker_monitoring"]["summary"]["components_never_seen"] == 6
    assert "worker_monitoring" in payload
    assert "schedule_monitoring" in payload



@pytest.mark.django_db
def test_schedule_monitoring_reports_unconfigured_without_claiming_failure(monkeypatch):
    from apps.control_plane.schedule_monitoring import collect_schedule_reliability_snapshot

    monkeypatch.delenv("NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS", raising=False)
    monkeypatch.delenv("NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS", raising=False)
    snapshot = collect_schedule_reliability_snapshot()
    assert snapshot["status"] == "unconfigured"
    assert snapshot["summary"]["unconfigured"] == 2
    assert {item["status"] for item in snapshot["schedules"]} == {"unconfigured"}


@pytest.mark.django_db
def test_schedule_monitoring_detects_overdue_and_failed_execution(monkeypatch):
    from apps.control_plane.schedule_monitoring import collect_schedule_reliability_snapshot

    now = timezone.now()
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS", "300")
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS", "300")
    monkeypatch.setenv("NEXORA_SCHEDULE_GRACE_SECONDS", "60")
    ControlPlaneWorkerHeartbeat.objects.create(
        component_id="day-date-push-delivery-task",
        instance_id="test-scheduler",
        application="day-date",
        name="Push delivery task",
        component_type=ControlPlaneWorkerHeartbeat.ComponentType.SCHEDULER,
        status=ControlPlaneWorkerHeartbeat.Status.SUCCEEDED,
        last_started_at=now - timedelta(minutes=10),
        last_finished_at=now - timedelta(minutes=10),
        last_success_at=now - timedelta(minutes=10),
        run_count=3,
    )
    ControlPlaneWorkerHeartbeat.objects.create(
        component_id="day-date-reminder-task",
        instance_id="test-scheduler",
        application="day-date",
        name="Date reminder task",
        component_type=ControlPlaneWorkerHeartbeat.ComponentType.SCHEDULER,
        status=ControlPlaneWorkerHeartbeat.Status.FAILED,
        last_started_at=now - timedelta(seconds=90),
        last_finished_at=now - timedelta(seconds=80),
        run_count=2,
        last_error_type="RuntimeError",
    )

    snapshot = collect_schedule_reliability_snapshot(checked_at=now)
    statuses = {item["id"]: item["status"] for item in snapshot["schedules"]}
    assert statuses["day-date-push-delivery-task"] == "overdue"
    assert statuses["day-date-reminder-task"] == "failed"
    assert snapshot["summary"]["overdue"] == 1
    assert snapshot["summary"]["failed"] == 1


@pytest.mark.django_db
def test_schedule_monitoring_rejects_invalid_interval(monkeypatch):
    from apps.control_plane.schedule_monitoring import collect_schedule_reliability_snapshot

    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS", "0")
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS", "not-a-number")
    snapshot = collect_schedule_reliability_snapshot()
    assert snapshot["summary"]["invalid_config"] == 2
    assert {item["status"] for item in snapshot["schedules"]} == {"invalid_config"}


@pytest.mark.django_db
def test_operations_alert_center_includes_overdue_scheduler(monkeypatch):
    from apps.control_plane import mobile_api

    now = timezone.now()
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS", "300")
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS", "300")
    monkeypatch.setenv("NEXORA_SCHEDULE_GRACE_SECONDS", "60")
    user = NexoraUser.objects.create(
        email="scheduler-operations-owner@example.com",
        display_name="Scheduler Operations Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.OWNER)
    ControlPlaneWorkerHeartbeat.objects.create(
        component_id="day-date-push-delivery-task",
        instance_id="test-scheduler",
        application="day-date",
        name="Push delivery task",
        component_type=ControlPlaneWorkerHeartbeat.ComponentType.SCHEDULER,
        status=ControlPlaneWorkerHeartbeat.Status.SUCCEEDED,
        last_started_at=now - timedelta(minutes=10),
        last_finished_at=now - timedelta(minutes=10),
        last_success_at=now - timedelta(minutes=10),
        run_count=4,
    )

    def healthy(**kwargs):
        return {
            "status": "healthy",
            "latency_ms": 1,
            "checked_at": kwargs["checked_at"],
            "details": {},
        }

    monkeypatch.setattr(mobile_api, "database_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "firebase_configuration_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "api_route_diagnostic", lambda routes, **kwargs: healthy(**kwargs))
    monkeypatch.setattr(mobile_api, "overall_operations_status", lambda diagnostics: "healthy")
    monkeypatch.setattr(mobile_api, "route_inventory", lambda: [])

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.get("/api/v1/control-center/operations/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["scheduler_monitoring"]["status"] == "degraded"
    assert payload["metrics"]["scheduler"]["overdue"] == 1
    assert any(
        alert["source"] == "scheduler" and "overdue" in alert["title"]
        for alert in payload["alerts"]
    )


@pytest.mark.django_db
def test_configured_schedule_without_execution_waits_for_first_run(monkeypatch):
    from apps.control_plane.schedule_monitoring import collect_schedule_reliability_snapshot

    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS", "300")
    monkeypatch.setenv("NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS", "600")
    snapshot = collect_schedule_reliability_snapshot()
    assert snapshot["status"] == "awaiting_first_run"
    assert {item["status"] for item in snapshot["schedules"]} == {"awaiting_first_run"}
