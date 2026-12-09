from datetime import timedelta

import pytest
from django.utils import timezone

from apps.control_plane.audit import (
    ControlPlaneAuditEventType,
    record_control_plane_audit,
)
from apps.control_plane.models import ControlPlaneOperatorAction
from apps.control_plane.operator_action_monitoring import collect_operator_action_monitoring_snapshot
from apps.identity.models import NexoraUser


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
