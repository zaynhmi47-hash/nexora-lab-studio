from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType, record_control_plane_audit
from apps.control_plane.models import ControlPlaneOperatorAction
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_cleanup_dry_run_reports_expired_receipts_without_deleting_them():
    actor = NexoraUser.objects.create(
        email="receipt-retention@example.com",
        display_name="Receipt Retention",
        status=NexoraUser.Status.ACTIVE,
    )
    receipt = ControlPlaneOperatorAction.objects.create(
        actor=actor,
        idempotency_key_hash="a" * 64,
        request_fingerprint="b" * 64,
        action_type="nexverse_upload_reconcile",
        target_session_id="00000000-0000-0000-0000-000000000001",
        status=ControlPlaneOperatorAction.Status.COMPLETED,
        response_status=200,
        response_payload={"acknowledged_bytes": 10},
    )
    ControlPlaneOperatorAction.objects.filter(pk=receipt.pk).update(
        created_at=timezone.now() - timedelta(days=100)
    )

    output = StringIO()
    with override_settings(CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS=90):
        call_command("cleanup_operator_action_receipts", "--dry-run", stdout=output)

    assert "DRY RUN: 1" in output.getvalue()
    assert ControlPlaneOperatorAction.objects.filter(pk=receipt.pk).exists()


@pytest.mark.django_db
def test_cleanup_deletes_only_expired_completed_receipts_and_preserves_audit_events():
    actor = NexoraUser.objects.create(
        email="receipt-cleanup@example.com",
        display_name="Receipt Cleanup",
        status=NexoraUser.Status.ACTIVE,
    )
    expired = ControlPlaneOperatorAction.objects.create(
        actor=actor,
        idempotency_key_hash="c" * 64,
        request_fingerprint="d" * 64,
        action_type="nexverse_upload_reconcile",
        target_session_id="00000000-0000-0000-0000-000000000002",
        status=ControlPlaneOperatorAction.Status.COMPLETED,
        response_status=200,
        response_payload={"acknowledged_bytes": 20},
    )
    processing = ControlPlaneOperatorAction.objects.create(
        actor=actor,
        idempotency_key_hash="e" * 64,
        request_fingerprint="f" * 64,
        action_type="nexverse_upload_reconcile",
        target_session_id="00000000-0000-0000-0000-000000000003",
        status=ControlPlaneOperatorAction.Status.PROCESSING,
    )
    ControlPlaneOperatorAction.objects.filter(pk=expired.pk).update(
        created_at=timezone.now() - timedelta(days=100)
    )
    audit = record_control_plane_audit(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_RECONCILED,
        actor=actor,
        metadata={"session_id": "00000000-0000-0000-0000-000000000002"},
    )

    with override_settings(CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS=90):
        call_command("cleanup_operator_action_receipts")

    assert not ControlPlaneOperatorAction.objects.filter(pk=expired.pk).exists()
    assert ControlPlaneOperatorAction.objects.filter(pk=processing.pk).exists()
    assert ControlPlaneAuditEvent.objects.filter(pk=audit.pk).exists()


@pytest.mark.django_db
def test_cleanup_rejects_invalid_retention_configuration():
    with override_settings(CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS=0):
        with pytest.raises(Exception, match="must be a positive integer"):
            call_command("cleanup_operator_action_receipts")
