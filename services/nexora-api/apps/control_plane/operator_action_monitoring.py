"""Deterministic, read-only anomaly signals for privileged operator actions."""
from __future__ import annotations

from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from .audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
from .models import ControlPlaneOperatorAction

CONFLICT_THRESHOLD_24H = 3
FAILED_RECONCILIATION_THRESHOLD_1H = 3
ACTIONS_PER_OPERATOR_THRESHOLD_1H = 10


def collect_operator_action_monitoring_snapshot(*, now=None) -> dict:
    now = now or timezone.now()
    window_24h = now - timedelta(hours=24)
    window_1h = now - timedelta(hours=1)

    conflicts_24h = ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT,
        success=False,
        occurred_at__gte=window_24h,
    ).count()
    failed_reconciliations_1h = ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
        success=False,
        occurred_at__gte=window_1h,
        metadata__failure_stage="operator_reconcile",
    ).count()

    operator_bursts = list(
        ControlPlaneOperatorAction.objects.filter(created_at__gte=window_1h)
        .values("actor_id")
        .annotate(action_count=Count("id"))
        .filter(action_count__gte=ACTIONS_PER_OPERATOR_THRESHOLD_1H)
        .values_list("action_count", flat=True)
    )
    burst_operator_count = len(operator_bursts)
    burst_action_count = sum(operator_bursts)

    alerts = []
    if conflicts_24h >= CONFLICT_THRESHOLD_24H:
        alerts.append({
            "id": "operator-idempotency-conflicts-24h",
            "severity": "warning",
            "title": "Konflik idempotensi berulang",
            "count": conflicts_24h,
            "message": (
                f"{conflicts_24h} konflik penggunaan Idempotency-Key tercatat dalam 24 jam. "
                "Periksa Audit Explorer untuk menilai konteksnya."
            ),
        })
    if failed_reconciliations_1h >= FAILED_RECONCILIATION_THRESHOLD_1H:
        alerts.append({
            "id": "operator-reconciliation-failures-1h",
            "severity": "warning",
            "title": "Kegagalan rekonsiliasi berulang",
            "count": failed_reconciliations_1h,
            "message": (
                f"{failed_reconciliations_1h} rekonsiliasi provider gagal dalam satu jam. "
                "Tidak ada chunk upload yang diulang otomatis."
            ),
        })
    if burst_operator_count:
        alerts.append({
            "id": "operator-action-burst-1h",
            "severity": "warning",
            "title": "Lonjakan aksi operator",
            "count": burst_operator_count,
            "message": (
                f"{burst_operator_count} operator masing-masing melakukan sedikitnya "
                f"{ACTIONS_PER_OPERATOR_THRESHOLD_1H} aksi dalam satu jam "
                f"({burst_action_count} aksi pada kelompok tersebut). "
                "Verifikasi apakah aktivitas sesuai pekerjaan yang dijadwalkan."
            ),
        })

    return {
        "checked_at": now.isoformat(),
        "status": "degraded" if alerts else "healthy",
        "window": {"hours": 24, "short_window_hours": 1, "started_at": window_24h.isoformat()},
        "summary": {
            "idempotency_conflicts_24h": conflicts_24h,
            "failed_reconciliations_1h": failed_reconciliations_1h,
            "operators_with_action_burst_1h": burst_operator_count,
            "actions_by_burst_operators_1h": burst_action_count,
            "alerts": len(alerts),
        },
        "thresholds": {
            "idempotency_conflicts_24h": CONFLICT_THRESHOLD_24H,
            "failed_reconciliations_1h": FAILED_RECONCILIATION_THRESHOLD_1H,
            "actions_per_operator_1h": ACTIONS_PER_OPERATOR_THRESHOLD_1H,
        },
        "alerts": alerts,
        "limitations": [
            "Sinyal dihitung dari audit event dan receipt aksi yang tersimpan; ini bukan deteksi fraud atau bukti kompromi akun.",
            "Ambang batas adalah aturan operasional awal dan belum dikalibrasi terhadap baseline produksi.",
            "Identitas operator, key idempotensi, fingerprint, dan detail provider tidak ditampilkan dalam ringkasan ini.",
            "Deteksi bersifat read-only; tidak memblokir operator, mengubah sesi, atau mengulang transfer.",
        ],
    }
