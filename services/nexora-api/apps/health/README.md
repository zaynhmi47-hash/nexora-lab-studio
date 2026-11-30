# Health domain (Django)

This is the backend domain boundary for Nexora Health. The current implementation includes profile ownership, explicit delegation, versioned consent, append-only access-change auditing and authenticated profile APIs.

## Implemented domain primitives

- `HealthProfile`: health-data boundary linked to the canonical `identity.NexoraUser`.
- `HealthProfileMember`: explicit profile-level delegation with role, registered scopes, expiry and revocation.
- `HealthConsent`: purpose-specific, versioned consent with grant/revocation/expiry state.
- `HealthAccessAuditEvent`: append-only events for profile creation, grants, revocations and sensitive profile reads, with actor, subject, grantee, policy version, scopes and correlation ID.
- `can_access_profile(...)`: fail-closed authorization. Delegated access requires active membership and matching active consent.
- `grant_profile_access(...)` / `revoke_profile_access(...)`: transactional services. Only the owner can grant; owner or grantee can revoke. Regrant supersedes earlier active consent.
- Profile API at `/api/v1/health/profiles/`: create/list profiles, read a profile, grant access and revoke access.

## API contract

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health/profiles/` | List profiles accessible to the authenticated identity |
| POST | `/api/v1/health/profiles/` | Create a profile owned by the authenticated identity |
| GET | `/api/v1/health/profiles/{profile_id}/` | Read one authorized profile |
| POST | `/api/v1/health/profiles/{profile_id}/access-grants/` | Owner grants explicit scoped access |
| DELETE | `/api/v1/health/profiles/{profile_id}/access-grants/` | Owner or grantee revokes access |

The API derives the actor from Firebase-backed Nexora authentication. It does not accept an actor/owner ID from the client. Private or inaccessible profile IDs return 404 to reduce resource enumeration. Profile creation and every profile list/detail read are audited; profile creation and its audit event commit atomically. Delegated scopes are allowlisted; arbitrary scope strings are rejected.

## Security invariants

- Profile owner is the only actor granted implicit owner access.
- Inactive identities and archived/deleted profiles are denied.
- Delegated grants are scoped, revocable and time-bounded.
- Consent must match the profile owner, grantee, purpose, scope and active time window.
- Family relationship or membership alone is insufficient.
- Consent and membership writes go through application services; direct client CRUD is prohibited.
- Audit events reject instance updates/deletes and queryset update/delete operations at the application layer. Production still requires restricted database roles and tamper-evident external retention.
- Health data is not used for AI training by default.

## Clinical-data boundaries and remaining work

The repository now includes medical-record, private-attachment, vital-measurement and medication APIs with profile-scoped authorization and sensitive-access auditing. These are foundational data-management workflows, not a certified electronic health record or clinical decision-support system. Clinical coding dictionaries, encounter grouping, clinician credential verification, interoperability standards, consent/legal review, retention/export/correction/deletion controls, monitoring, rate limits and threat modeling remain required before production use.

## Next backend stages

1. Harden all Health API validation, pagination, rate limits and operational audit monitoring.
2. Add notification schedule preview, daylight-saving/timezone-change handling and device-level delivery diagnostics.
2. Complete retention, export, correction and deletion workflows across records, attachments, vitals and medications.
3. Add clinician credential verification, encounter grouping and standards-based interoperability.
4. Add device ingestion with provenance, source verification and reconciliation.
5. Review delegated-consent UX, threat model, privacy/legal requirements and clinical safety before production.


## Medical records foundation

The medical-record slice adds typed records with explicit provenance and verification state. Supported record types include clinical notes, diagnosis entries, allergies, procedures, laboratory results, imaging, vaccinations and discharge summaries. Each record captures when the event occurred, who recorded it, and whether the source is patient-reported, a clinician document or an import.

### Medical records API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health/profiles/{profile_id}/records/` | List records with `records.read` scope |
| POST | `/api/v1/health/profiles/{profile_id}/records/` | Create a record with `records.write` scope |
| GET | `/api/v1/health/profiles/{profile_id}/records/{record_id}/` | Read one record |
| PATCH | `/api/v1/health/profiles/{profile_id}/records/{record_id}/` | Update a record with `records.write` scope |

Reads, creates and updates produce append-only audit events. Delegated read and write scopes are evaluated independently. Only the profile owner can set a record's verification state to verified or disputed; all records default to unverified. A patient-reported entry is not presented as a clinician-confirmed diagnosis.

### Deliberate limits

This stage stores structured record metadata and text only. It does not expose public document URLs or claim to provide secure binary attachment storage. Private file storage, malware scanning, signed downloads, retention/export workflows and clinical interoperability are separate follow-up work. Clinical coding dictionaries, encounter grouping and clinician credential verification also remain future work.


## Delegated access management
- `GET /api/v1/health/profiles/{profile_id}/access-grants/` lists access grants and the latest consent state for the profile owner only; the read is audited.
- `POST` creates/replaces a scoped grant and appends a versioned consent record.
- `DELETE` revokes a grant. Authorization checks both the active membership and a matching active consent on every protected request, so revocation blocks delegated reads/writes immediately.
- The mobile access-management screen is owner-only and supports grant listing, scope selection and revocation. It requires the recipient's canonical Nexora user UUID; family relationship alone does not grant access.


## Medication reminders (mobile, device-local)

- Medication schedules remain authoritative in the Health API. The mobile app derives local reminders from active medication records; no duplicate reminder schedule or sensitive medication name is stored in a push-notification service.
- Reminders are opt-in and require OS notification permission. Android uses a dedicated `Pengingat obat` channel; iOS uses the system notification permission.
- The mobile scheduler creates a rolling 14-day window in the device's local timezone, respects medication start/end dates, and re-syncs when the medication screen is loaded or the app returns to the foreground. A maximum of 60 pending notifications is maintained for iOS pending-notification limits.
- Paused, completed, discontinued and as-needed medications are not scheduled. Weekly schedules require one or more ISO weekdays (Monday=1 through Sunday=7) and at least one valid time; invalid or empty schedules are rejected by the API and model validation.
- Pausing a medication or disabling reminders cancels its pending local notifications on the next synchronization. Device-local reminders are not a substitute for clinical instructions and are not guaranteed delivery by the operating system.
- These are local notifications only; remote push delivery, cross-device reminder preferences, and server-side reminder orchestration are not implemented.


### Medication schedule reliability
- Fixed frequencies require exactly one time for daily, two for twice-daily, and three for three-times-daily schedules. Weekly schedules require one or more ISO weekdays and at least one time. Custom schedules require at least one time; as-needed medications do not create automatic reminders.
- The mobile app displays a local-time preview of the next occurrences and rebuilds local notifications from active profiles when the app process starts.
- Reminder synchronization for an individual profile only replaces that profile's reminders. Device-local schedules are recalculated when the app is reopened or the medication screen is refreshed, including after timezone changes.
- Local notifications are best-effort OS reminders, not guaranteed medication delivery or a substitute for clinician instructions. Android/iOS reboot and timezone behavior still requires physical-device validation.

- Reminder reconciliation is failure-safe: new OS notifications are scheduled before old profile-owned requests are cancelled. If scheduling fails, newly created requests are rolled back and the previous schedule remains active.
- A wall-clock time that does not exist during a spring-forward DST transition is skipped rather than silently shifted to another local time. Reopening the app recalculates future dates using the current device timezone. Fall-back repeated-hour behavior follows the device runtime's local `Date` resolution and requires device validation.


### Medical record corrections and history

- `PATCH /api/v1/health/profiles/{profile_id}/records/{record_id}/` stores an immutable snapshot of the previous record before applying corrections. Clients may provide an optional `change_reason` (maximum 500 characters).
- `GET /api/v1/health/profiles/{profile_id}/records/{record_id}/revisions/` returns prior snapshots to actors with `records.read`; it is profile-scoped and uses the same delegated-access checks as the record itself.
- Revision snapshots preserve prior clinical content, provenance, verification status, recorder and update timestamp. They are append-only: model saves, queryset updates and deletes are rejected.
- Every correction remains covered by the existing `record.updated` audit event; revision-history reads are also recorded as `record.read`. Correction history does not change verification state automatically.
