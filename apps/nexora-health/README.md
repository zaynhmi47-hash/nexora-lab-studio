# Nexora Health

**Product status:** Approved in the Nexora ecosystem.  
**Implementation status:** Health profiles, consent/access grants, audited medical-record APIs, private attachment metadata/upload/download endpoints, vital measurements, medication management, and initial mobile workflows for medical records, vitals and medication are implemented. The shared ClamAV adapter, bounded Health scan worker and mobile document picker/upload workflow are implemented; shared mobile authentication wiring, ClamAV deployment/scheduling, deleted-object purge scheduling and production privacy controls remain in progress.

Nexora Health is the integrated personal and family health platform within Nexora. It brings health profiles, medical records, vital monitoring, medication support, fitness, nutrition, connected devices and carefully bounded AI assistance into one parent application.

## Product principles
- One parent application with domain modules, not disconnected health apps.
- Reuse Nexora Core identity and shared infrastructure; keep health-domain ownership in the Health domain.
- Treat health data as sensitive personal data with explicit consent, least-privilege access, object-level authorization and auditability.
- Separate user-entered observations, consumer-device readings and clinician/laboratory records.
- AI supports understanding and preparation; it does not diagnose or replace healthcare professionals.
- Health data is not available for AI training by default.

## Planned modules
| Module | Scope |
|---|---|
| Health Profiles | Personal health profile and reported conditions |
| Consent & Access | Purpose-bound consent and delegated profile access |
| Medical Records | Encounters, documents and laboratory results |
| Vital Monitoring | Measurements, history, provenance and quality flags |
| Medication | Medication lists, schedules and adherence logs |
| Fitness & Activity | Activity history and fitness goals |
| Nutrition & Sleep | Food, hydration and sleep records |
| Family Health | Explicitly delegated family access |
| Devices & IoT | Device registry and validated measurement ingestion |
| AI Health | Consent-aware, safety-bounded assistant |
| Analytics & Alerts | Trends, reminders and carefully scoped alerts |
| Healthcare Network | Provider-facing integrations when approved |

## Implemented backend
Backend lives in `services/nexora-api` and reuses Nexora Core identity and authentication.

- Models: `HealthProfile`, `HealthProfileMember`, `HealthConsent`, `HealthAccessAuditEvent`, `MedicalRecord`, `VitalMeasurement`, `Medication` and `MedicationDoseLog`.
- Fail-closed profile authorization with explicit delegated scopes and active consent.
- Transactional grant/revoke application services and append-only access audit events.
- Versioned API routes under `/api/v1/health/`:
  - `GET/POST /profiles/`
  - `GET /profiles/{profile_id}/`
  - `POST/DELETE /profiles/{profile_id}/access-grants/`
  - `GET/POST /profiles/{profile_id}/records/`
  - `GET/PATCH /profiles/{profile_id}/records/{record_id}/`
  - `GET/POST /profiles/{profile_id}/records/{record_id}/attachments/`
  - `GET /profiles/{profile_id}/attachments/{attachment_id}/download/`
  - `GET/POST /profiles/{profile_id}/vitals/`
  - `GET/POST /profiles/{profile_id}/medications/`
  - `PATCH /profiles/{profile_id}/medications/{medication_id}/`
  - `GET/POST /profiles/{profile_id}/medications/{medication_id}/doses/`
- Authentication actor is derived from the Nexora/Firebase-backed request; clients cannot supply an owner or actor ID.
- Private profile/record lookups avoid resource enumeration. Health reads and writes are audited.
- Medical attachments use the shared private object-storage port and a non-public namespace; random storage keys are never returned to clients. Uploads validate extension, MIME, signature and a 15 MB limit. A durable bounded worker verifies stored size and SHA-256, then uses the shared fail-closed ClamAV adapter. Clean files become downloadable; malware/integrity failures are quarantined; scanner or storage outages return items to pending with exponential retry backoff (30 seconds up to 6 hours). Claim tokens fence stale workers, and system scan events are distinguished from user audit actors. Authenticated downloads stream through the API with no-store and nosniff headers. The API rechecks stored size and SHA-256 at download time; tampered objects are quarantined and never returned. Run `python manage.py scan_pending_health_attachments --limit 20` from a private worker process.
- Vital values preserve metric, unit, measured timestamp and source provenance; blood pressure supports systolic and diastolic values.
- Medication records preserve dosage, route, frequency, schedule times, start/end dates, instructions and source type. Dose logs distinguish taken from skipped and prevent duplicate logs for the same scheduled timestamp.
- Delegated users require the relevant `vitals.read/write` or `medications.read/write` scope and active consent.

## Implemented mobile foundation
Workspace: `apps/nexora-health/mobile` (Expo SDK 57 / Expo Router 57).

- Health dashboard with profile creation, loading, empty/error states and pull-to-refresh.
- Medical records screen supports private profile-scoped history and self-reported text records with event dates, source metadata and explicit unverified status. Mobile file-picker/upload UI supports PDF/JPEG/PNG selection, 15 MB client-side precheck, upload progress and per-record scan status. Server-side validation remains authoritative; uploaded files stay inaccessible until the deployed scanner returns a clean verdict.
- Vital monitoring screen supports manual capture and history for blood pressure, heart rate, temperature, weight, height, blood glucose and oxygen saturation.
- Medication screen supports medication entry, schedule metadata, pause/resume, taken/skipped dose logging and dose history.
- API base URL is configured with `EXPO_PUBLIC_NEXORA_API_URL`.
- Authentication is injected using `configureHealthSession()`; this workspace does not create a duplicate login or Firebase identity layer.
- Medication schedule data is stored, but local/push notifications are not yet active.

## Local development
From repository root:
```bash
pnpm install
pnpm --filter nexora-health-mobile typecheck
pnpm --filter nexora-health-mobile start
```

Set `EXPO_PUBLIC_NEXORA_API_URL` to the API origin without the `/api/v1` suffix. The app must receive an access-token provider from the approved shared Nexora authentication integration before authenticated requests can succeed. Do not place tokens or service credentials in Expo public environment variables.

## Not production-ready
The current implementation is a development foundation, not a clinically validated or production-ready medical platform. Remaining work includes shared mobile auth integration, ClamAV service deployment and worker scheduling/monitoring, device ingestion and trend charts, retention/export/correction workflows, security/privacy review, observability, clinical safety review and operational readiness.

## Repository layout
- `AGENT.md`: product ownership, security and implementation rules.
- `mobile/`: Expo Router client.
- `web/`: future web client workspace.
- Backend domain: `services/nexora-api/apps/health/`.

## Next milestones
1. Wire mobile to the canonical Nexora session provider without duplicating identity.
2. Add reminder scheduling and notification preferences with timezone-aware delivery and consent.
3. Extend vitals with device ingestion, received timestamps, quality flags, trend visualizations and clinically reviewed reference guidance.
4. Deploy and monitor the shared ClamAV worker, validate the mobile document picker/upload on Android and iOS, then implement retention/export/deletion workflows for private medical attachments.
5. Add family/delegate UX for consent grant, expiry and revocation.
6. Add AI Health only after safety policy, consent boundaries and source citations are established.


### Private attachment worker operations

Run these commands from `services/nexora-api` in separate scheduled worker processes:

```bash
python manage.py scan_pending_health_attachments --limit 20
python manage.py purge_deleted_health_attachments --limit 50
```

The scan worker fails closed: unavailable ClamAV or private storage never marks an attachment clean. The purge worker retries storage deletion for tombstoned attachments; deleted items are excluded from all user-facing list/download lookups immediately. Schedule both commands with operational monitoring and alert on repeated retries before enabling production uploads.
