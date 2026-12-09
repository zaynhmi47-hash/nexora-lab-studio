# Nexora API Environment

## Isolation model

The Django backend owns its Python environment under `services/nexora-api/.venv/`. This directory is local/Codespaces-only and is ignored by Git.

Frontend and shared JavaScript packages use the root pnpm workspace. The workspace uses `nodeLinker: isolated`, so packages must declare every dependency they import.

Do not install frontend packages into the Python environment, and do not add Python packages to the root Node workspace.

## Local development

From `services/nexora-api`:

### Windows PowerShell

```powershell
.\\scripts\\bootstrap.ps1
.\\.venv\\Scripts\\Activate.ps1
python manage.py runserver
```

### macOS/Linux/Codespaces

```bash
chmod +x scripts/bootstrap.sh
./scripts/bootstrap.sh
source .venv/bin/activate
python manage.py runserver
```

The bootstrap script creates `.venv`, installs `requirements/development.txt`, creates a local `.env` from `.env.example` when missing, and runs `manage.py check`.

## Environment files

- `.env.example` is committed and contains placeholders/default development values.
- `.env` is local-only and must never be committed.
- Production secrets must be supplied by the deployment environment/secret manager, not stored in Git.

## Dependency sets

- `requirements/base.txt`: runtime dependencies shared by environments.
- `requirements/development.txt`: local development and test tooling.
- `requirements/testing.txt`: CI/test-only dependencies.
- `requirements/production.txt`: production server dependencies.

CI creates a fresh Python 3.12 virtual environment and installs dependencies from these requirement files independently of pnpm.

## Scheduler reliability monitoring

The Control Center Jobs endpoint can detect overdue executions only after the deployment supplies the real schedule cadence. Configure these values in the API/worker runtime environment using the same cadence as the actual scheduler:

- `NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS`: interval in seconds for `run_dating_push_outbox`.
- `NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS`: interval in seconds for `run_date_plan_reminders`.
- `NEXORA_SCHEDULE_GRACE_SECONDS`: tolerated delay after the next expected run; defaults to 60 seconds.

Leave an interval blank until its production schedule is defined. Invalid or non-positive values are reported as invalid configuration. These settings do not create or launch cron jobs; configure the scheduler separately and keep its cadence aligned with the environment values.

## Security incident escalation

- `NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS`: interval in seconds for the `escalate_security_incidents` management command.
- `NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS`: interval in seconds for the `deliver_incident_notifications` management command.
- Keep the value blank until deployment configures the actual scheduler cadence. The Jobs endpoint reports `unconfigured` until a valid interval and execution heartbeat exist.
- The escalation command applies initial acknowledgement/resolution SLAs: critical 15/60 minutes, warning 60/240 minutes, informational 240/1,440 minutes.
- The command writes in-app notifications for authorized operators and immutable audit events. It does not send email, SMS, Expo push, or provision a scheduler. Deployment must schedule the command explicitly and align the interval setting with that schedule.

## Push token registration

- `NEXORA_PUSH_TOKEN_ENCRYPTION_KEY` is a Fernet key generated with `Fernet.generate_key()`. Supply it through the deployment secret manager; never commit the actual key.
- The API stores the FCM token encrypted and stores a keyed hash for collision checks. Token values are never returned by device APIs.
- Authenticated clients register at `POST /api/v1/identity/devices/push-token/` with `device_id`, `push_token`, `platform` (`android` or `ios`), and optional `display_name`. Disable with `DELETE` to the same endpoint and the `device_id`.
- Device revocation and global session revocation clear push credentials. The token registration endpoint remains disabled with HTTP 503 until the encryption key is configured.
- Incident push delivery uses a durable per-notification/per-device outbox. The `deliver_incident_notifications --limit 100` command sends to opted-in, active Android devices through the Firebase Admin messaging adapter. Configure `NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS` to match the actual deployment scheduler; a blank value keeps schedule monitoring unconfigured and does not create a scheduler.
- Delivery retries use bounded exponential backoff (up to five attempts). Invalid/unregistered FCM tokens are disabled. Provider errors are reduced to safe error class codes; raw tokens are decrypted only in the worker process and are never returned by APIs or written to audit logs.
- Delivery is at-least-once across worker crashes: the unique notification/device receipt prevents normal duplicate enqueueing, but a process crash after Firebase accepts a message and before the receipt is marked sent can cause redelivery. A stable Android notification tag makes repeated tray notifications for the same incident notification replace one another when Android renders them; this is not provider-side exactly-once delivery and cannot prevent duplicate foreground/data-message handling. In-app notifications remain available independently of push delivery.
- The current delivery worker handles Android FCM tokens only. iOS/APNs, live-device verification, and production scheduler provisioning remain pending.
