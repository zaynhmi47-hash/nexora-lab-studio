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
