# Nexora Office Mobile

Internal Nexora owner/employee operations app. Built with Expo, React Native, Expo Router and TypeScript.

## Setup

1. Copy `.env.example` to `.env`.
2. Set `EXPO_PUBLIC_NEXORA_API_URL` to the reachable Django API base URL.
3. Set Firebase web-app configuration values for the Firebase project used by Nexora Authentication.
4. Install dependencies from the monorepo root with `pnpm install`.
5. Run `pnpm --filter @nexora/nexora-office-mobile start`.

For a physical device, do not use `localhost` for the API URL. Use the development machine's reachable LAN address or a secure development tunnel.

## Quality checks

Run `pnpm --filter @nexora/nexora-office-mobile typecheck` from the monorepo root after changing screens or API contracts.

## Security

The app obtains Firebase ID tokens through Firebase Authentication and sends them to Django as Bearer tokens. It does not contain Firebase Admin credentials or direct privileged database access. Django remains authoritative for ControlPlanePrincipal status and permissions.

## Initial implementation scope

- Firebase email/password sign-in foundation.
- Authenticated Django API client.
- Operations overview and application registry read views.
- Operator account and sign-out.
- Owner-only operator inventory, role changes and account enable/disable controls.
- Read-only Security Center backed by existing Nexora Identity login events and device registry.
- Paginated Audit Explorer for Control Plane events, with event type, outcome, actor and target filters; metadata is reduced through a server-side allowlist.
- Read-only Operations Monitoring and Alert Center with database/Firebase-configuration/API-inventory checks and 24-hour failed-audit alerts.
- Cross-account security data requires the Control Plane `security.read` permission; responses are no-store and omit raw device fingerprints, auth claims, IP addresses and inferred locations.
- Session revocation remains a separate follow-up workflow; the Audit Explorer requires `audit.read`, and Operations Monitoring requires `services.read`.

## Ecosystem Integration Monitoring

- Read-only `GET /api/v1/control-center/integrations/` uses the canonical application registry and Django route inventory; it does not create a second registry.
- The mobile Integrations tab shows route registration per registered application and Firebase configuration state.
- Route registration is evidence that a Django URL is mounted, not proof of application uptime or successful end-to-end requests. Firebase is checked for configuration only.
- The API returns an evidence-based discovery inventory of synchronization-like workflows. It distinguishes same-database domain reconciliation, Nexverse asset upload, and device-local reminder/calendar synchronization from true cross-app data transfer.
- The inventory is static audit metadata, not runtime telemetry. No cross-app sync pipeline or central sync ledger was verified, and no zero-failure metric is implied.
- Access uses the existing `services.read` permission. Responses are no-store and no credentials or provider secrets are exposed.

## Background Job Monitoring

- Read-only `GET /api/v1/control-center/jobs/` aggregates existing durable queues from Nexverse and Day-Date; it does not create a generic replacement queue.
- The monitored sources are Nexverse asset validation and manuscript extraction, plus Day-Date Moment media, cleanup, moderation, push delivery and date-plan reminder jobs.
- Queue metrics include pending, processing, succeeded, failed, cancelled, retrying, stale processing leases and pending backlog older than 15 minutes.
- Operations Alert Center consumes failed, stale-lease and overdue-backlog conditions from the same aggregator.
- The dashboard deliberately withholds raw worker errors, fencing tokens, payloads, user identifiers and object keys.
- This is database-backed queue telemetry, not worker-process or scheduler uptime. Production worker supervision and schedule configuration remain deployment responsibilities.
- Cross-application data synchronization is still not instrumented; these are domain background jobs, not a universal sync ledger. The Integrations tab separately lists audited non-cross-app workflows without presenting them as sync metrics.


## Worker & Scheduler Execution Monitoring

- The Jobs tab now includes execution heartbeats for the registered Nexverse and Day-Date management-command entrypoints.
- Heartbeats record command start, finish, success/failure, run count and exception class only; raw exception text and host/instance identifiers are not returned to mobile clients.
- The dashboard distinguishes never-seen components, active runs, stale-running records and completed/failed executions. A running record older than 30 minutes is flagged for review.
- These records prove that a command executed; they do not prove that a worker process remains alive between batches. The repository contains no verified production schedule definition, so missed-schedule detection is not claimed.
- Configure `NEXORA_WORKER_INSTANCE_ID` when distinct deployment instances need stable separation. If omitted, the backend derives an internal instance key from the host name; that key is never serialized by the API.


## Scheduler Reliability Monitoring

- The Jobs tab includes schedule reliability for the Day-Date push-delivery and date-reminder commands.
- Missed-run detection is enabled only when the deployment configures the corresponding interval environment variable in seconds.
- `NEXORA_SCHEDULE_GRACE_SECONDS` controls the tolerated delay (default 60 seconds).
- Missing intervals appear as `unconfigured`; invalid values appear as `invalid_config`. A configured schedule without any recorded execution appears as `awaiting_first_run`.
- The monitor compares the last command start with the configured interval and grace period. It does not provision or execute cron/systemd/Kubernetes schedules.
- Configure interval values to match the real production scheduler cadence; do not copy arbitrary example values into production.


## Nexverse Upload Lifecycle Monitoring

- Added a read-only Uploads tab backed by GET /api/v1/control-center/uploads/, gated by the existing services.read permission.
- The API aggregates existing NexverseUploadSession records; it does not create a second queue or store file payloads.
- The dashboard displays session lifecycle counts, expired-but-open sessions, stale verification leases, stale processing leases, and a bounded list of failed/rejected/expired sessions.
- Failure rows expose only session ID, asset type, state, timestamp, malware scan state and a boolean indicating whether an error exists. Filenames, storage paths, raw processing errors, checksums, resumable provider credentials and user identity are not returned.
- Transfer progress is not inferred from client state. Only provider-acknowledged resumable offsets exist in the upload session; fallback Firebase client uploads do not currently provide server-side transfer progress telemetry.
- This dashboard is observational only. It does not retry, cancel, delete, or publish assets. READY is not equivalent to publication.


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

- Operator provider-status reconciliation requires an `Idempotency-Key` header. The client reuses the same key after ambiguous network failures, allowing the backend to replay a previously committed response rather than contacting Cloud Storage again.
- The backend stores only a SHA-256 digest of the key and a request fingerprint. A unique constraint scopes keys to the operator; the fingerprint prevents reusing one key for a different upload session.
- Successful and failed provider calls store a sanitized response receipt in the same transaction as the session lock and audit event. Replayed requests do not execute another provider call or create duplicate reconciliation events. A deliberate new attempt uses a fresh key.
- Audit Explorer metadata now includes allowlisted action/session IDs, action type, failure stage, provider byte counts and completion indicator. Idempotency digests, fingerprints, provider credentials, response bodies and raw exception messages are excluded.
- The Uploads tab shows the latest operator action receipts only when the principal also has `audit.read`; the general upload snapshot does not disclose operator history to service-read-only roles.
- A key reused for a different operation returns HTTP 409 and creates a dedicated append-only idempotency-conflict audit event.



## Security Incident Escalation

- Incidents carry acknowledgement and resolution deadlines based on severity. The initial policy is critical 15/60 minutes, warning 60/240 minutes and informational 240/1,440 minutes.
- `escalate_security_incidents` advances overdue incidents to escalation level 1 or 2 and creates deduplicated in-app notifications for authorized operators.
- The Incidents tab shows SLA deadlines, escalation level and the operator's notification inbox. Marking a notification read is audited.
- Configure `NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS` to match the actual scheduler cadence. Blank means unconfigured; the code does not create a production schedule.
- At this stage, in-app notifications remain the fallback; native push delivery is implemented in the following worker section. Email and SMS are not included.


## Native Security Push Token Registration

- The Security Center offers explicit opt-in registration for Android native device push tokens using Expo Notifications.
- Android native FCM tokens are sent to the authenticated Django Identity endpoint. The stable app-scoped device identifier is stored locally; the raw push token is never persisted in AsyncStorage or returned by the API.
- Backend storage is encrypted using `NEXORA_PUSH_TOKEN_ENCRYPTION_KEY`; the API stores a keyed token hash for collision checks. Device/session revocation clears push credentials.
- Android builds must include the `expo-notifications` config plugin and be rebuilt after native configuration changes. Expo Go is not a valid production push test environment.
- This client path currently enables Android only. iOS APNs/FCM token mapping and live native verification require separate configuration.
- Token registration alone does not prove delivery. Server-side delivery is handled by the Django outbox worker described below; physical-device verification is still required.


## Android push token registration

- The Security Incidents screen provides an explicit opt-in/out control for Android device push registration.
- The app requests Android notification permission, creates the `security-incidents` notification channel, obtains the native device token through `expo-notifications`, and registers it with the authenticated Identity API.
- The stable app device identifier is stored locally in AsyncStorage. The server encrypts the token and never returns its raw value.
- Configure the Android Firebase application for the same Firebase project used by the backend and provide the matching `google-services.json` through the native Expo/EAS build configuration. Do not commit service-account credentials or private keys.
- Build a new native Android development/production binary after changing native notification configuration; Expo Go is not a valid verification target for native FCM device-token delivery.
- iOS is intentionally not enabled in this flow: native iOS tokens are APNs tokens and require a separate APNs delivery adapter/provider. Do not submit APNs tokens to the FCM-only delivery path.
- The backend persists one delivery receipt per incident notification and opted-in Android device. `deliver_incident_notifications --limit 100` dispatches through Firebase Admin Messaging, retries transient failures with bounded exponential backoff (maximum five attempts), and disables unregistered/invalid tokens.
- Delivery status is returned in the authorized incident inbox without exposing device tokens. Delivery is at-least-once across process crashes; a crash after provider acceptance can cause redelivery. A stable Android notification tag replaces an already displayed tray notification for the same incident; it does not provide exactly-once delivery or prevent duplicate foreground/data-message handling. In-app notifications are unaffected by push failures.
- Configure `NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS` to match the actual deployment scheduler. The repository does not provision cron/systemd/EAS jobs. iOS/APNs and physical-device end-to-end verification remain pending.

## Security Incident Push Operations Runbook

- Production deployment sequence, Firebase credential requirements, encryption-key handling, scheduler setup, monitoring, recovery, rollback and physical-device acceptance checks are documented in [the Security Incident Push Operations Runbook](../../../services/nexora-api/docs/SECURITY_INCIDENT_PUSH_OPERATIONS_RUNBOOK.md).

## Incident Push Interaction & Acceptance Checks

- Notification presentation is initialized at app launch so incident pushes can display while the app is foregrounded; Android channel configuration remains `security-incidents`.
- Tapping a push carrying `type=security_incident` routes an authenticated operator to the Incidents tab. The handler also checks the last notification response on cold start and deduplicates the same request identifier during the current app session.
- The notification tap is a navigation shortcut only. It does not mark the inbox item as read; the operator must use the audited “Tandai dibaca” action in the Incidents screen.
- Validate on a physical Android build: foreground display, background tray display, cold-start tap, warm-start tap, signed-out tap followed by sign-in, and inbox read-state behavior. Expo Go is not a valid native FCM acceptance target.
- Run `pnpm --filter @nexora/nexora-office-mobile typecheck` from the monorepo root after changes. A passing typecheck does not replace device-level FCM verification.
