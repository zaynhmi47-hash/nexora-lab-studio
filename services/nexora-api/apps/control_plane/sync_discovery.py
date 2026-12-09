"""Evidence-based inventory of synchronization-like workflows across Nexora apps.

This is discovery metadata, not runtime telemetry. It deliberately excludes
workflows that do not move application data across Nexora app boundaries.
"""

SYNC_WORKFLOW_DISCOVERY = (
    {
        "id": "gamification-domain-reconciliation",
        "name": "Learning completion to Gamification activity",
        "source": "Learning, Tajwid and Arabic completion records",
        "target": "GamificationActivity",
        "classification": "same_database_domain_reconciliation",
        "tracking_status": "not_cross_app_sync",
        "evidence": "GamificationService.sync_from_domains() reconciles domain completion rows into the shared activity ledger when recent activity is read.",
        "monitoring_note": "Same-backend database reconciliation; it is not a separate cross-app transfer or durable sync job.",
    },
    {
        "id": "nexverse-creator-asset-upload",
        "name": "Nexverse creator asset upload",
        "source": "Nexverse mobile creator",
        "target": "Nexora API upload session and Firebase Storage fallback",
        "classification": "asset_upload_pipeline",
        "tracking_status": "asset_pipeline_only",
        "evidence": "The mobile client prefers authenticated Django resumable upload and falls back to Firebase Storage only when the resumable endpoint is unavailable.",
        "monitoring_note": "Asset upload and processing are not cross-app data synchronization. Existing processing jobs are monitored in Jobs Center; transfer lifecycle telemetry is separate.",
    },
    {
        "id": "nexora-muslim-prayer-reminder-resync",
        "name": "Prayer reminder rescheduling",
        "source": "Prayer schedule and local reminder preferences",
        "target": "Device-local notifications",
        "classification": "local_device_resync",
        "tracking_status": "not_cross_app_sync",
        "evidence": "The mobile app recalculates and schedules local notifications when reminder preferences or app foreground state require resynchronization.",
        "monitoring_note": "Device-local notification state; no cross-app data transfer is involved.",
    },
    {
        "id": "dating-date-plan-calendar-sync",
        "name": "Date Planner calendar synchronization",
        "source": "Date Planner accepted plan",
        "target": "User device calendar",
        "classification": "local_device_sync",
        "tracking_status": "not_cross_app_sync",
        "evidence": "The mobile client maps Date Planner records to device calendar events and maintains local event mappings and cleanup state.",
        "monitoring_note": "Synchronization is between the Dating client and the device calendar, not between Nexora applications.",
    },
)


def collect_sync_workflow_discovery_snapshot() -> dict:
    """Return a static, reviewed inventory without inventing runtime metrics."""
    return {
        "status": "discovery_only",
        "metrics_available": False,
        "message": (
            "Audit menemukan proses rekonsiliasi domain, upload aset, dan sinkronisasi "
            "lokal perangkat, tetapi belum menemukan pipeline transfer data lintas "
            "aplikasi Nexora yang dapat dipantau sebagai satu operasi."
        ),
        "observed_workflows": [dict(item) for item in SYNC_WORKFLOW_DISCOVERY],
        "next_instrumentation_scope": (
            "Instrumentasikan hanya kontrak transfer lintas aplikasi yang telah "
            "disetujui dan memiliki source of truth, idempotency key, lifecycle status, "
            "retry policy, serta aturan retensi yang jelas."
        ),
    }
