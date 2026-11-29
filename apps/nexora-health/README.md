# Nexora Health

**Product status:** Officially approved in the Nexora ecosystem.  
**Implementation status:** Backend profile, consent/delegation, audit, and structured medical-record APIs exist on the current implementation branch. Expo mobile foundation is being introduced in parallel. Web client, vital measurements, medication, private attachments, and production privacy controls remain pending.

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

## Current backend
- Django domain at `services/nexora-api/apps/health`.
- Profile ownership, explicit delegated membership, purpose-specific versioned consent, transactional grant/revoke services and append-only access audit.
- Profile APIs: list/create/detail and scoped access grant/revoke.
- Structured medical-record APIs: list/create/detail/update with profile-level authorization and audit events.
- Medical records distinguish patient-reported, clinician-document and imported sources; verification defaults to unverified.

## Client workspaces
- `mobile/`: Expo Router application. Initial navigation, privacy-first dashboard, records/profile empty states and typed API client are in progress.
- `web/`: not yet scaffolded.

## Production blockers
- Review and test authorization, consent revocation and read-audit coverage.
- Add bounded pagination and query-efficient audit strategy.
- Add private attachment storage, malware scanning, signed downloads and retention/export/deletion.
- Add vital measurement provenance and validation before any device ingestion.
- Complete privacy impact assessment, threat model, operational monitoring and applicable regulatory review.
- Integrate Nexora identity/session and runtime configuration into mobile; do not store access tokens in plain application storage.

## Validation status
GitHub source inspection only. No local Expo typecheck, Django tests, migration check or runtime verification has been performed in this editing session.
