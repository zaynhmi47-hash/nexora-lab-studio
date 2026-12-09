"""Deterministic, conservative policy for Nexverse upload operator recovery.

The policy never retries transfer bytes. It only permits a fresh provider-status
reconciliation when an active backend-owned resumable session can be inspected.
"""
from __future__ import annotations

from apps.nexverse.assets import NexverseUploadSession


RECONCILABLE_FAILURE_STAGES = frozenset({
    "resumable_start",
    "status_reconciliation",
    "chunk_transfer",
    "operator_reconcile",
})


def upload_recovery_policy(*, session, failure_stage: str, now) -> dict:
    """Return a safe operator action for one incident without mutating state."""
    base = {
        "action": "none",
        "action_label": "Tidak ada aksi otomatis",
        "reason_code": "",
        "reason": "",
        "retry_transfer_allowed": False,
    }
    if session is None:
        return {
            **base,
            "reason_code": "session_not_found",
            "reason": "Sesi upload tidak ditemukan; buat sesi baru melalui alur creator.",
        }
    if failure_stage not in RECONCILABLE_FAILURE_STAGES:
        return {
            **base,
            "reason_code": "failure_stage_not_supported",
            "reason": "Tahap kegagalan ini tidak mendukung rekonsiliasi provider.",
        }
    if session.status != NexverseUploadSession.Status.CREATED:
        return {
            **base,
            "reason_code": "lifecycle_not_resumable",
            "reason": "Lifecycle aset sudah berubah; jangan mengulang transfer dari Control Plane.",
        }
    if session.expires_at <= now:
        return {
            **base,
            "reason_code": "session_expired",
            "reason": "Sesi telah kedaluwarsa; creator harus membuat sesi upload baru.",
        }
    if not session.resumable_session_uri_encrypted:
        return {
            **base,
            "reason_code": "provider_session_unavailable",
            "reason": "Sesi resumable provider tidak tersedia; status transfer tidak dapat diverifikasi.",
        }
    return {
        **base,
        "action": "reconcile_provider_status",
        "action_label": "Rekonsiliasi status provider",
        "reason_code": "provider_status_reconciliation_only",
        "reason": "Baca offset yang diakui provider. Tidak mengirim chunk, retry, atau mengubah lifecycle aset.",
    }
