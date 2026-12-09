# Nexora Office — Mobile and Backend Foundation

## Product decision

Nexora Office is the private internal control and operations application for Nexora owners and explicitly authorized employees. The former document-product definition in this directory is superseded by this decision. Document editing, spreadsheets, presentations and PDF tools must not be presented as Office's internal administration scope.

## Runtime architecture

- Client: Expo Router, React Native, TypeScript.
- API: Django REST Framework under `services/nexora-api`.
- Authentication: Firebase Authentication ID token.
- Canonical identity: internal Nexora UUID resolved by the existing Firebase identity authentication adapter.
- Authorization: enabled `ControlPlanePrincipal` and server-side `ControlPlanePermission`.
- Persistence: Django/PostgreSQL. Firebase remains an external provider for authentication and selected infrastructure integrations.

## First API contract

`GET /api/v1/control-center/overview/`

Requires Firebase Bearer authentication and `dashboard.read` on an enabled Control Plane principal.

Returns:
- operator email and Control Plane role;
- overall status;
- database, Firebase configuration and API diagnostics;
- registered application inventory and route counts;
- checked timestamp.

The endpoint must not return secrets, ID tokens, raw provider configuration or request bodies.

`GET /api/v1/control-center/principals/` returns the operator inventory and available roles to an enabled owner only. `PATCH /api/v1/control-center/principals/` updates an existing operator role and/or enabled state. Both operations use the Firebase Bearer identity, server-side owner enforcement, immutable audit events, and last-active-owner protection. This does not provision new Nexora identities or send invitations; those require a separate identity onboarding flow.

## Delivery sequence

1. Mobile shell, Firebase sign-in and authenticated API client.
2. Read-only overview and application registry.
3. Principal management and role/permission views.
4. Security events and audit explorer.
5. Operations monitoring, alerts and controlled actions.
6. Integration status and ecosystem-wide audit.

Each privileged action requires backend permission enforcement, audit recording and negative authorization tests.


## Security Center mobile contract

`GET /api/v1/control-center/security/?limit=30` returns a permission-gated, read-only overview for enabled Control Plane principals with `security.read`. It reuses the existing IdentityLoginEvent and IdentityDevice records; it does not create a second login-history or device store.

The response is capped at 100 login events and 100 devices. It exposes event type/time, associated Nexora user email, and minimal device presentation fields. Raw provider claims, auth_time, device fingerprint hashes, IP addresses and inferred geographic locations are excluded. The response is marked no-store.

Firebase session revocation is intentionally not exposed as a per-device action: the current provider adapter revokes refresh tokens account-wide. A future administrative action must clearly confirm that scope, require `security.manage`, record an audit event, and preserve a safe reauthentication path.


## Audit Explorer mobile contract

`GET /api/v1/control-center/audit/?page=1&page_size=25` requires an enabled Control Plane principal with `audit.read`. The API supports filtering by event type, success outcome, actor email, target email, and ISO-8601 time boundaries. Page size is capped at 50 and responses are no-store.

The endpoint reuses the immutable `ControlPlaneAuditEvent` model. It returns actor/target identity references and a deliberately restricted metadata summary (role changes, enabled-state changes, safe reason and error-type fields). It never serializes the raw metadata object, correlation IDs, credentials, request payloads, IP addresses or provider claims. The mobile screen currently exposes event type, outcome, actor and target filters; time-window filters remain available through the API for a later UI increment.


## Operations Monitoring and Alert Center

`GET /api/v1/control-center/operations/` requires an enabled Control Plane principal with `services.read`. It returns no-store service diagnostics for the database, Firebase configuration and API route inventory, plus a 24-hour count of failed Control Plane audit events. Alerts are derived per request: unavailable service checks produce critical alerts; degraded checks and failed administrative audit events produce warnings. The endpoint does not create duplicate alert records, mutate services, restart processes or send push notifications.

Monitoring scope is intentionally explicit: Firebase is checked for configuration only (no provider network probe), and API health reflects route inventory rather than external uptime. The UI refreshes on demand; alerts are not real-time notifications. Raw exception messages and failed-event identities/metadata are not exposed.

## Nexora Office — Ecosystem Integration Monitoring

- Added `GET /api/v1/control-center/integrations/` guarded by the existing enabled-principal + `services.read` permission.
- Reuses `APPLICATION_REGISTRY`, `application_snapshot()` and `route_inventory()` to report route registration evidence per application; no duplicate application registry is created.
- Reports Firebase configuration state through the existing configuration diagnostic. It does not claim a provider network/uptime check.
- The mobile Integrations tab displays registered route counts, Firebase configuration and explicit monitoring limitations.
- Added an evidence-based discovery inventory for four observed workflows: learning-domain reconciliation into GamificationActivity, Nexverse creator asset upload, Nexora Muslim local prayer-reminder rescheduling, and Dating Date Planner device-calendar synchronization.
- The API reports `sync_monitoring.status=discovery_only` and `metrics_available=false`. These flows are explicitly classified as same-backend reconciliation, asset upload, or device-local synchronization—not cross-app sync.
- No verified cross-app data-transfer pipeline or central sync ledger was found. No failure count is fabricated, and no migration, new credential store, write action, alert delivery or remediation workflow is introduced.
- Backend regression tests cover RBAC and the evidence/limitation contract. CI must be checked against the resulting commit before declaring this slice verified.

## Nexora Office — Background Job Monitoring

- Added a read-only aggregation layer in `apps/control_plane/job_monitoring.py` over existing durable job models; no new queue table, Celery dependency or migration was introduced.
- Current monitored sources: Nexverse asset processing and manuscript extraction; Day-Date Moment media processing, storage cleanup, moderation, push delivery and date-plan reminders.
- Added `GET /api/v1/control-center/jobs/`, guarded by enabled Control Plane principal + `services.read`, with no-store response behavior.
- Metrics include pending, processing, succeeded, failed, cancelled, retrying, stale processing leases and pending work older than 15 minutes.
- Operations API and Alert Center now include failed jobs, stale leases and overdue queue backlog.
- Recent failures expose only job reference, queue, attempt count, timestamp and a boolean indicating whether an error exists. Raw exception messages and object/user secrets are not returned.
- The dashboard reports durable database state only; it does not prove worker or scheduler liveness. Cross-app data synchronization remains a separate uninstrumented capability.


## Worker Execution Heartbeats

- Added `ControlPlaneWorkerHeartbeat` and migration `0008_controlplaneworkerheartbeat` to store execution evidence for registered management-command workers and scheduled tasks.
- Added `apps/control_plane/worker_monitoring.py` with a context manager that records start, success/failure, run count and exception class. The exception message is never stored by this telemetry helper.
- Instrumented Nexverse asset/manuscript workers and Day-Date Moment media/moderation, push-delivery and date-reminder commands.
- Extended the existing permission-gated `GET /api/v1/control-center/jobs/` response with `worker_monitoring`; the Jobs tab displays per-component execution status.
- Instance identifiers are retained internally for multi-instance separation and omitted from API output. Set `NEXORA_WORKER_INSTANCE_ID` explicitly when a deployment requires stable instance identity.
- This is command execution telemetry, not process liveness. A stale `running` heartbeat (>30 minutes) is flagged; no schedule interval is assumed because production scheduler configuration is not present in the repository. Missed-schedule detection and live process probes remain outstanding.


## Scheduler Reliability Monitoring

- Added `apps/control_plane/schedule_monitoring.py` to evaluate registered Day-Date push-delivery and date-reminder execution timestamps against deployment-provided intervals.
- The Jobs API returns schedule status, interval, grace period, last execution, next expected due time and lateness.
- Added `NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS`, `NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS` and `NEXORA_SCHEDULE_GRACE_SECONDS` configuration.
- Unconfigured intervals are never treated as missed schedules. Invalid/non-positive values are surfaced as configuration errors.
- This monitoring layer does not create or run cron/systemd/Kubernetes jobs; production deployment must configure the scheduler separately and align the interval values.


## Nexverse Upload Lifecycle Monitoring

- Added apps/control_plane/nexverse_upload_monitoring.py to aggregate the existing Nexverse upload-session state machine and its processing-job lease evidence.
- Added permission-gated, no-store GET /api/v1/control-center/uploads/ for operators with services.read. No new model, migration, queue or Firebase dependency was introduced.
- Metrics include created, verifying, uploaded, processing, ready, failed, rejected and expired sessions; plus expired-but-open, stale-verification and stale-processing conditions.
- Recent failure records are bounded and sanitized. They omit filenames, owner details, object paths, raw error text, checksums, provider session URIs and job claim tokens.
- The Expo Router Nexora Office app now includes an Uploads tab with lifecycle metrics, alerts, recent failure indicators and monitoring limitations.
- Transfer byte progress is not claimed for client-side Firebase fallback uploads; provider-acknowledged resumable offset is available only in the backend-owned resumable path. No retry or remediation action is exposed.


## Nexverse Upload Transfer Progress & Recovery Visibility

- The Control Plane upload snapshot now includes up to 20 active backend-owned resumable sessions with byte progress derived only from the persisted provider-acknowledged offset and expected object size.
- The response distinguishes transfer in progress, provider offset at expected size (awaiting upload completion verification), and zero acknowledged bytes. It does not interpret a completed byte transfer as an uploaded/verified asset.
- Aggregate counts cover all active resumable sessions, while the detail list is bounded. The UI labels progress as the last provider acknowledgement, not a live client estimate.
- Asset-processing failures remain a separate metric from transfer state. Transfer request failures returned transiently by upload APIs are not currently persisted as an incident stream and are therefore not counted as transfer failures.
- Firebase client-side fallback sessions without a backend-owned resumable provider session remain unobservable at byte level. The dashboard does not query provider bearer URLs, retry chunks, cancel sessions, or mutate upload state.
- The status endpoint used by the creator upload client remains responsible for reconciling the live provider offset. The Office monitoring endpoint is read-only and displays the last persisted acknowledgement.


## Upload Failure Incidents & Controlled Reconciliation

- Provider failures during resumable session initialization, provider status checks and chunk transfer are recorded as append-only Control Plane audit events. Event metadata contains only upload session ID, fixed failure stage and exception class; it excludes provider session URI, response body, filenames, object paths and raw error text.
- Nexora Office shows a bounded list of recent transfer incidents. These are separate from asset-processing failures.
- Operator-triggered provider reconciliation is available only to principals with `operations.manage`. It asks Cloud Storage for the acknowledged offset, persists that offset and writes a reconciliation audit event.
- Reconciliation does not send chunks, retry transfer requests, cancel sessions, alter asset lifecycle status or mark an upload as complete. The creator completion endpoint must still verify the stored object before status can become `uploaded`.
- No general-purpose retry or destructive recovery action is exposed in Office.


## Operator Action Idempotency & Audit Trail

- Added `ControlPlaneOperatorAction` as a durable idempotency receipt, uniquely constrained by operator and SHA-256 key digest. It records a request fingerprint, operation type, target upload session, response status and sanitized response payload.
- Added migrations `0010_controlplaneoperatoraction` and `0011_upload_recovery_idempotency_audit`. The raw `Idempotency-Key` is never stored. A reused key for another target is rejected with HTTP 409 and an append-only conflict audit event.
- Updated the upload reconciliation endpoint to replay the original response for duplicate requests, including after the upload lifecycle changes. Provider reads, offset persistence, action receipt and audit event share a database transaction under the upload-session row lock.
- Provider failures are stored as completed receipts as well, preventing accidental duplicate provider calls after a lost response. A new deliberate attempt requires a new idempotency key.
- Extended Audit Explorer's strict metadata allowlist for action ID, session ID, action type, failure stage, provider byte counts and provider completion indicator. The UI displays bounded action history only to principals with `audit.read`.
- No transfer chunk retry, lifecycle transition, upload completion inference, or additional background queue was introduced.


## Operator Action Receipt Retention

- Added `cleanup_operator_action_receipts` to remove only completed idempotency receipts older than `CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS` (default 90 days).
- The command supports `--dry-run` and bounded deletion (`--limit`, default 1,000; maximum 10,000). In-progress receipts are excluded.
- The command must be scheduled by the deployment using its existing scheduler. No production cadence is assumed or provisioned by this repository change.
- Receipt cleanup is separate from the immutable `ControlPlaneAuditEvent` ledger. The command never touches audit events; audit retention remains independently configured and defaults to indefinite retention.
- Backend tests cover dry-run, completed-only deletion, audit preservation and invalid retention configuration.


## Operator Action Anomaly Monitoring

- Added a read-only aggregation over existing `ControlPlaneAuditEvent` and `ControlPlaneOperatorAction` records; no separate anomaly/event store or worker was introduced.
- Added initial rolling-window signals: 3+ idempotency conflicts/24h, 3+ failed provider reconciliations/1h, and 10+ actions by one operator/1h.
- The Uploads API returns the aggregate only to principals with `audit.read`; users with `services.read` but without audit permission receive `null` and no action history.
- Added an actor/creation-time index for bounded-window operator action aggregation and migration `0012_operator_action_actor_created_index`.
- The Expo Uploads screen displays aggregate counts and alerts without operator identifiers, key hashes, request fingerprints or provider details.
- Thresholds are initial operational heuristics, not a fraud score. Detection is read-only and does not block accounts or alter uploads. Baseline calibration remains a production follow-up.
- Tests cover threshold detection, time-window exclusion, identity redaction and API permission gating.



## Security Incident Escalation & Notification Workflow

- Added acknowledgement and resolution deadlines to security incidents. Initial SLA policy: critical 15/60 minutes, warning 60/240 minutes, informational 240/1,440 minutes.
- Added `escalate_security_incidents` as a bounded management command (`--limit`, default 100, maximum 1,000), tracked by the existing Control Plane worker heartbeat.
- Level 1 escalation is emitted when an open incident misses its acknowledgement deadline. Level 2 is emitted when an active incident misses its resolution deadline.
- Added a recipient-scoped in-app notification inbox for the assigned authorized operator, or active security/operations managers when no eligible assignee exists. Unique constraints prevent duplicate notifications for the same incident, recipient and level.
- Notification acknowledgement is permission-gated and creates an append-only audit event. Escalation transitions also create audit events; no automatic account blocking or punitive action is performed.
- Nexora Office Incidents displays SLA deadlines, escalation level, unread notification count and notification acknowledgement.
- `NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS` must match the real deployment scheduler cadence. This repository does not configure cron, systemd, Celery Beat or Kubernetes schedules. External email/SMS/push delivery is not included in this stage.

## Security Incident Assignment

- The incident API exposes an assignable-operator list only to operators with `operations.manage`.
- Eligible assignees must be enabled Control Plane principals with `operations.manage` or `security.manage`; auditors and disabled principals cannot receive incidents.
- The Expo Router incident screen supports assigning and clearing an incident owner using the existing audited PATCH endpoint. No duplicate assignment model was introduced.
- Assignment changes remain covered by the existing `SECURITY_INCIDENT_UPDATED` append-only audit event.
- Push delivery is not yet enabled. The existing Firebase Admin messaging adapter is available, but the Office mobile app has no registered push-token lifecycle or delivery outbox yet. The next slice must implement secure token registration, recipient preferences, bounded delivery retries and provider delivery receipts before claiming end-to-end push delivery.

