# Security Incident Push Operations Runbook

This runbook deploys the existing Control Plane incident escalation and Android FCM outbox workers. It does not provision a scheduler, Firebase project, Android application, or production secrets.

## 1. Deployment prerequisites

Before enabling either scheduled command, confirm all of the following:

- Django production settings, HTTPS, database backups, and secret management are configured.
- The backend Firebase Admin SDK is configured for the same Firebase project as the Android application.
- The runtime identity has permission to send Firebase Cloud Messaging messages.
- `FIREBASE_CREDENTIALS_FILE` points to a private service-account JSON file outside the repository, or Application Default Credentials are available to the worker process. Never commit service-account JSON or paste private keys into logs.
- `NEXORA_PUSH_TOKEN_ENCRYPTION_KEY` is a valid Fernet key. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and store it in the deployment secret manager. Keep the key stable and backed up securely: losing or changing it makes already-registered device tokens undecryptable. If the key is lost, users must opt in again and register fresh tokens.
- Android app configuration uses the matching Firebase project and the native binary has been rebuilt with the notification plugin and matching `google-services.json`.
- The API database migrations have been applied.

Do not enable the push schedule while Firebase credentials or the encryption key are missing. In-app incident notifications remain available without FCM.

## 2. Release and migration sequence

Run from `services/nexora-api` using the production virtual environment and production settings:

```bash
python manage.py check --deploy
python manage.py showmigrations identity control_plane
python manage.py migrate --noinput
python manage.py showmigrations identity control_plane
```

Confirm the device push-token and incident notification/outbox migrations are marked applied. Deploy the API and worker from the same release revision so that models, migrations, and command implementations remain compatible.

Set these environment values in both the API and worker environments:

- `NEXORA_PUSH_TOKEN_ENCRYPTION_KEY`: required to decrypt registered device tokens.
- `FIREBASE_PROJECT_ID`: project identifier used by the backend Firebase integration.
- `FIREBASE_CREDENTIALS_FILE`: private service-account file path, or leave empty when ADC is configured.
- `NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS`: actual scheduler interval for escalation, in seconds.
- `NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS`: actual scheduler interval for FCM delivery, in seconds.
- `NEXORA_SCHEDULE_GRACE_SECONDS`: tolerated delay after the next expected run; defaults to 60 seconds.

The two schedule intervals must match the real scheduler configuration. Do not set them to illustrative values before the scheduler is active. A blank interval is intentionally reported as unconfigured.

## 3. Controlled first execution

After deploying and verifying secrets, run each command manually during a monitored maintenance window:

```bash
python manage.py escalate_security_incidents --limit 100
python manage.py deliver_incident_notifications --limit 100
```

These are live operations, not dry runs. Escalation can create operator inbox notifications; delivery can send real push notifications to opted-in Android devices. Start with the bounded default batch and inspect command output. Both commands reject limits outside 1..1000 and update their worker execution heartbeat.

Check the Control Center Jobs view after execution. Confirm that the components `control-plane-incident-escalation-task` and `control-plane-incident-push-delivery-task` have recent completed executions. Schedule monitoring remains unconfigured until actual interval values and execution heartbeats are both present.

## 4. Scheduler configuration

Use the deployment platform's supported scheduler (for example cron, systemd timers, or Kubernetes CronJobs). Configure two independent recurring jobs:

1. `python manage.py escalate_security_incidents --limit 100`
2. `python manage.py deliver_incident_notifications --limit 100`

Choose cadence based on the operational SLA, expected queue volume, provider quotas, and database capacity. Set each `NEXORA_SCHEDULE_..._SECONDS` value to the exact corresponding schedule interval. Avoid overlapping executions of the same command; keep the worker batch bounded and monitor backlog before increasing frequency or limits.

The repository does not install or activate cron/systemd/Kubernetes schedules. A successful management command invocation alone does not prove that a recurring scheduler is configured.

## 5. Monitoring and expected behavior

Monitor these signals in Nexora Office and deployment logs:

- Recent worker heartbeat and success/failure for both components.
- Pending, sending, retry, sent, failed, and skipped delivery totals.
- Retry age and growing pending backlog.
- Device registration opt-in status and delivery results in the authorized incident inbox.
- Firebase credential, permission, quota, and network errors using safe exception-class codes only.

The delivery worker uses a durable notification/device outbox, bounded exponential retry, and a maximum of five attempts. Invalid or unregistered device tokens are disabled. A stable Android notification tag can replace an already-rendered tray notification for the same incident notification.

Delivery is at-least-once, not exactly-once. A crash after Firebase accepts a message but before the database receipt is marked sent can cause redelivery. The Android notification tag does not prevent duplicate foreground/data-message handling. Do not use the provider message ID as proof that a person saw or opened a notification.

## 6. Recovery and rollback

- If Firebase is unavailable or credentials are invalid, pause the FCM scheduler first. Correct credentials/permissions, then run one bounded delivery batch and inspect results before resuming.
- If pending/retry backlog grows, inspect worker heartbeats, database health, Firebase quotas, and sanitized error classes. Do not manually edit delivery rows to force success.
- If the worker is repeatedly crashing, stop its schedule, preserve the database state, deploy a corrected release, then resume with a bounded batch. Stale sending claims are reclaimed by the worker after its lease timeout; exhausted attempts are not resent.
- If the encryption key is lost, do not generate a replacement and assume old tokens will work. Existing ciphertext cannot be recovered with a new key. Restore the original key from secure backup or ask users to opt in again after rotating the key.
- To roll back push delivery, disable only the FCM delivery schedule and leave the in-app notification inbox and escalation workflow running. Do not delete outbox rows or device registrations as a routine rollback.
- To pause escalation as well, disable its scheduler explicitly. Existing incidents and inbox notifications remain persisted.

## 7. Verification boundary

CI validates backend behavior and API guardrails, not production Firebase credentials, scheduler execution, or real Android delivery. Before declaring production readiness, test on a physical Android device with the release-equivalent native build:

- Opt in and confirm the device appears as registered without exposing its token.
- Trigger a controlled test incident for an authorized recipient.
- Verify delivery while the app is backgrounded and foregrounded.
- Verify notification tap/deep-link behavior and mark-as-read state.
- Revoke the device and confirm future delivery is skipped or the token is cleared.
- Confirm the in-app inbox remains usable when FCM is disabled or unavailable.

iOS/APNs delivery is outside the current implementation.
