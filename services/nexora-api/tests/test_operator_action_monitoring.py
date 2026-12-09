from datetime import timedelta

import pytest
from django.utils import timezone

from apps.control_plane.audit import (
    ControlPlaneAuditEventType,
    record_control_plane_audit,
)
from apps.control_plane.models import ControlPlaneOperatorAction, ControlPlanePrincipal, ControlPlaneRole
from apps.control_plane.operator_action_monitoring import collect_operator_action_monitoring_snapshot
from apps.identity.models import NexoraUser
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_operator_action_monitoring_is_healthy_without_threshold_breaches():
    now = timezone.now()
    snapshot = collect_operator_action_monitoring_snapshot(now=now)

    assert snapshot["status"] == "healthy"
    assert snapshot["summary"] == {
        "idempotency_conflicts_24h": 0,
        "failed_reconciliations_1h": 0,
        "operators_with_action_burst_1h": 0,
        "actions_by_burst_operators_1h": 0,
        "alerts": 0,
    }
    assert snapshot["alerts"] == []


@pytest.mark.django_db
def test_operator_action_monitoring_detects_conflicts_and_repeated_reconciliation_failures():
    actor = NexoraUser.objects.create(
        email="monitoring-operator@example.com",
        display_name="Monitoring Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    now = timezone.now()
    for _ in range(3):
        record_control_plane_audit(
            event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT,
            actor=actor,
            success=False,
            metadata={"reason_code": "idempotency_key_reused_for_different_request"},
        )
        record_control_plane_audit(
            event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
            actor=actor,
            success=False,
            metadata={
                "session_id": "00000000-0000-0000-0000-000000000001",
                "action_type": "nexverse_upload_reconcile",
                "failure_stage": "operator_reconcile",
                "error_type": "ProviderUnavailable",
            },
        )

    snapshot = collect_operator_action_monitoring_snapshot(now=now)
    alert_ids = {item["id"] for item in snapshot["alerts"]}
    assert snapshot["status"] == "degraded"
    assert snapshot["summary"]["idempotency_conflicts_24h"] == 3
    assert snapshot["summary"]["failed_reconciliations_1h"] == 3
    assert "operator-idempotency-conflicts-24h" in alert_ids
    assert "operator-reconciliation-failures-1h" in alert_ids
    serialized = str(snapshot)
    assert actor.email not in serialized
    assert str(actor.pk) not in serialized


@pytest.mark.django_db
def test_operator_action_monitoring_detects_per_operator_burst_without_exposing_identity():
    actor = NexoraUser.objects.create(
        email="burst-operator@example.com",
        display_name="Burst Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    for index in range(10):
        ControlPlaneOperatorAction.objects.create(
            actor=actor,
            idempotency_key_hash=f"{index:064x}",
            request_fingerprint="f" * 64,
            action_type="nexverse_upload_reconcile",
            target_session_id="00000000-0000-0000-0000-000000000002",
            status=ControlPlaneOperatorAction.Status.COMPLETED,
            response_status=200,
            response_payload={"acknowledged_bytes": index},
        )

    snapshot = collect_operator_action_monitoring_snapshot()
    burst = next(item for item in snapshot["alerts"] if item["id"] == "operator-action-burst-1h")
    assert burst["count"] == 1
    assert snapshot["summary"]["actions_by_burst_operators_1h"] == 10
    assert actor.email not in str(snapshot)
    assert str(actor.pk) not in str(snapshot)


@pytest.mark.django_db
def test_operator_action_monitoring_ignores_events_outside_detection_windows():
    actor = NexoraUser.objects.create(
        email="old-events@example.com",
        display_name="Old Events",
        status=NexoraUser.Status.ACTIVE,
    )
    old = timezone.now() - timedelta(hours=25)
    for _ in range(5):
        event = record_control_plane_audit(
            event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT,
            actor=actor,
            success=False,
            metadata={"reason_code": "idempotency_key_reused_for_different_request"},
        )
        type(event).objects.filter(pk=event.pk).update(occurred_at=old)

    snapshot = collect_operator_action_monitoring_snapshot()
    assert snapshot["summary"]["idempotency_conflicts_24h"] == 0
    assert snapshot["alerts"] == []


@pytest.mark.django_db
def test_upload_snapshot_exposes_anomaly_monitoring_only_with_audit_read_permission():
    owner = NexoraUser.objects.create(
        email="anomaly-owner@example.com",
        display_name="Anomaly Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    platform_admin = NexoraUser.objects.create(
        email="anomaly-platform@example.com",
        display_name="Anomaly Platform Admin",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=platform_admin, role=ControlPlaneRole.PLATFORM_ADMIN)

    owner_client = APIClient()
    owner_client.force_authenticate(user=owner)
    owner_response = owner_client.get("/api/v1/control-center/uploads/")
    assert owner_response.status_code == 200
    assert owner_response.json()["operator_action_monitoring"]["status"] == "healthy"
    assert owner_response.json()["actions"]["can_view_action_history"] is True

    platform_client = APIClient()
    platform_client.force_authenticate(user=platform_admin)
    platform_response = platform_client.get("/api/v1/control-center/uploads/")
    assert platform_response.status_code == 200
    assert platform_response.json()["operator_action_monitoring"] is None
    assert platform_response.json()["operator_actions"] == []
    assert platform_response.json()["actions"]["can_view_action_history"] is False
