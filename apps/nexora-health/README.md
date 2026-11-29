# Nexora Health

**Product status:** Officially approved in the Nexora ecosystem.  
**Implementation status:** Health profile, consent/access grants, audited medical-record APIs, vital-measurement APIs, and the initial Expo mobile vital-monitoring workflow are implemented. Shared mobile authentication wiring, medication, attachments and production privacy controls remain in progress.

Nexora Health is the integrated personal and family health platform within Nexora. It brings health profiles, medical records, vital monitoring, medication support, fitness, nutrition, connected devices and carefully bounded AI assistance into one parent application.

## Product principles
- One parent application with domain modules, not a collection of disconnected health apps.
- Reuse Nexora Core identity and shared infrastructure; keep health-domain ownership in the Health domain.
- Treat health data as sensitive personal data with explicit consent, least-privilege access, object-level authorization and auditability.
- Separate user-entered observations, consumer-device readings and clinician/laboratory records.
- AI supports understanding and preparation; it does not diagnose or replace healthcare professionals.
- Health data is not made available for AI training by default.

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

- `HealthProfile`, `HealthProfileMember`, `HealthConsent`, `HealthAccessAuditEvent`, `MedicalRecord` and `VitalMeasurement` models.
- Fail-closed profile authorization with explicit delegated scopes and active consent.
- Transactional grant/revoke application services and append-only access audit events.
- Versioned API routes under `/api/v1/health/`:
  - `GET/POST /profiles/`
  - `GET /profiles/{profile_id}/`
  - `POST/DELETE /profiles/{profile_id}/access-grants/`
  - `GET/POST /profiles/{profile_id}/records/`
  - `GET/PATCH /profiles/{profile_id}/records/{record_id}/`\n  - `GET/POST /profiles/{profile_id}/vitals/`
- Authentication actor is derived from the Nexora/Firebase-backed request; clients cannot supply an owner or actor ID.
- Private profile/record lookups avoid resource enumeration and sensitive reads/writes are audited.
- Vital measurement values preserve metric, unit, measured timestamp, source type/label and optional notes; blood pressure supports systolic and diastolic values.\n- Vital reads and writes are appended to the health access audit log.\n- API tests cover owner access, unrelated-user isolation, delegated scopes, grant/revoke, medical-record verification restrictions and vital measurement validation.

## Implemented mobile foundation
Workspace: `apps/nexora-health/mobile` (Expo SDK 54 / Expo Router 6).

- Health dashboard with profile creation, profile loading, empty/error/loading states and pull-to-refresh.
- Typed API client for profile creation/listing, medical records and vital measurement list/create endpoints.\n- Vital monitoring screen supports manual capture of blood pressure, heart rate, temperature, weight, height, blood glucose and oxygen saturation, plus history.
- API base URL is configured with `EXPO_PUBLIC_NEXORA_API_URL`.
- Authentication is intentionally injected using `configureHealthSession()`; this workspace does not create a duplicate login or Firebase identity layer.
- Health service modules are labelled as in development until their APIs and workflows are implemented.

## Local development
From repository root:
```bash
pnpm install
pnpm --filter nexora-health-mobile typecheck
pnpm --filter nexora-health-mobile start
```

Set `EXPO_PUBLIC_NEXORA_API_URL` to the API origin (for example, the local development server origin). The app must receive an access-token provider from the approved shared Nexora authentication integration before authenticated requests can succeed. Do not place tokens or service credentials in Expo public environment variables.

## Not production-ready
The current implementation is a development foundation, not a clinically validated or production-ready medical platform. Remaining work includes shared mobile auth integration, device ingestion and trend charts, private attachment storage, retention/export/correction workflows, security/privacy review, observability, clinical safety review and operational readiness.

## Repository layout
- `AGENT.md`: product ownership, security and implementation rules.
- `mobile/`: Expo Router client.
- `web/`: future web client workspace.
- Backend domain: `services/nexora-api/apps/health/`.

## Next milestones
1. Wire mobile to the canonical Nexora session provider without duplicating identity.
2. Extend vitals with device ingestion, received timestamps, quality flags, trend visualizations and clinically reviewed reference guidance.
3. Add private medical attachments with authorization, retention and export contracts.
4. Add medication schedules and adherence records.
5. Add family/delegate UX for consent grant, expiry and revocation.
6. Add AI Health only after safety policy, consent boundaries and source citations are established.
