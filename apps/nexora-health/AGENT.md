# Nexora Health — Product Agent Contract

## Mission
Nexora Health is the Nexora parent application for personal and family health management, health information, medical records, vital measurements, medication support, fitness, nutrition, connected devices and carefully bounded AI assistance.

## Product boundaries
- Nexora Health owns health-domain workflows and health records.
- Nexora Core remains the authority for Nexora identity, organizations, shared authorization primitives, audit infrastructure and provider integrations.
- A Nexora account is not itself a health profile. Health profiles and their access grants are health-domain concepts linked to the canonical Nexora user UUID.
- Do not duplicate login, identity-provider linking, generic files, notifications, payment infrastructure or AI provider gateways.
- Do not let other product domains read health records by default.

## Architecture
- Target: Modular Monolith → Service-Ready.
- Backend: existing `services/nexora-api` Django/DRF service; product-owned domain is `services/nexora-api/apps/health`.
- Database: PostgreSQL in deployed environments; preserve the repository's configured database abstraction for local/testing.
- Clients: Expo Router mobile under `mobile/`; web client under `web/` is a separate future workspace.
- External providers and devices must be accessed through explicit adapters/contracts, not imported into domain models.

## Existing implementation — do not duplicate
The repository already contains:
1. Health profile ownership, explicit profile membership, versioned purpose-specific consent and transactional grant/revoke services.
2. Fail-closed profile authorization and append-only access audit events.
3. Authenticated profile list/create/detail and access grant/revoke APIs.
4. Structured medical-record list/create/detail/update APIs with independent read/write scopes, source provenance, owner-only verification state and audit events.
5. Initial Expo Router mobile shell, privacy-first dashboard, records/profile empty states and typed API client.

These are source-inspected implementation claims, not a substitute for running tests or device builds. Re-check code and CI before extending them.

## Planned domains, introduced incrementally
1. Complete security review, authorization edge-case tests, bounded pagination and query-efficient audit strategy for existing profile/record APIs.
2. Medical-record private attachments: private object storage, malware scanning, signed download flow, retention/export/correction/deletion.
3. Vital measurements with provenance, units, measurement time, received time, source and validation state.
4. Medication schedules and adherence logs.
5. Fitness, nutrition and sleep records.
6. Family health delegation UX and consent lifecycle UX.
7. Device registry and validated measurement ingestion.
8. AI health orchestration and safety controls.
9. Provider integrations, analytics and alerts.

Do not add additional sensitive clinical resource types until the existing access/audit contract is tested and attachment/privacy lifecycle requirements are designed.

## Sensitive-data requirements
- Health information is sensitive personal data. Apply least privilege and deny-by-default access.
- Every read/write of sensitive records must be scoped to an authorized health profile and audited.
- Family membership never implies automatic medical-record access.
- Consent must be specific, revocable where legally/technically applicable, versioned and auditable.
- Never use health data for model training by default. Any secondary use requires a separate lawful basis, transparent purpose and explicit controls.
- Do not put medical details, tokens or secrets in logs, analytics events, crash reports or URLs.
- Encrypt transport and storage using deployment-approved controls; use private object storage for medical attachments.
- Establish retention, export, correction and deletion workflows consistent with applicable Indonesian and international law before production.
- AI is informational support, not a diagnostic authority. Escalate emergency symptoms to local emergency services/professionals and do not delay urgent care.

## Device and clinical-data integrity
- Preserve source, device identity, measured time, received time, unit, calibration/validation status and quality flags.
- Distinguish user-entered, consumer wearable, custom IoT and clinician/laboratory supplied data.
- Do not represent unvalidated consumer or DIY sensors as clinically accurate medical devices.
- Never infer diagnosis from a single measurement or present generic thresholds as individualized medical advice.

## API rules
- Use versioned contracts under `/api/v1/health/`.
- Every endpoint must define authentication, profile-level authorization, consent requirements, audit behavior, validation and error semantics.
- Never trust profile IDs, family relationships, roles or ownership claims supplied by the client without server-side verification.
- Use idempotency for ingestion and externally retried operations where duplicates would be harmful.
- Never expose private attachment object keys or permanent public URLs.

## Agent workflow
Before implementation, read root `AGENTS.md`, backend `services/nexora-api/AGENT.md`, and this file. Inspect existing Core patterns before introducing abstractions. Search for reusable identity, permission, audit and file capabilities.

After implementation, run targeted pytest, Django checks, migration checks and Ruff for changed paths. Include negative tests for cross-profile access, expired/revoked consent, scope escalation and audit immutability. Do not claim production readiness without security, privacy, clinical-safety and operational review.

## Definition of done
A feature is complete only when ownership and lifecycle are explicit, authorization is server-enforced, sensitive actions are audited, migrations are safe, API contracts are documented, failure behavior is defined, and relevant tests pass.
