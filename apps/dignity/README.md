# Dignity — Product & Implementation Status

Last updated: 2026-12-11

The Dignity tracker is included in the relevant CI path filters so documentation and progress changes receive fresh backend, frontend and API-guardrail validation.

## Product definition

Dignity is Nexora's lifelong human-development platform. It is not limited to LMS, SIAKAD, or job search. Six bounded domains connect through a privacy-aware Dignity Profile:

- **Learn** — structured learning, practice, outcomes, competency evidence and assessment.
- **Academic** — institution-authoritative education operations and records.
- **Grow** — personal goals, habits, reflection, milestones and development reviews.
- **Career** — career experiences, projects and professional evidence.
- **Research** — research projects, contributions, outputs and verification.
- **AI** — consent-aware assistance; not a diagnosis or an authority over official records.

Development cycle: Discover → Assess → Design → Learn → Practice → Reflect → Improve → Demonstrate → repeat.

The ten development pillars are lenses for reflection and planning, not diagnostic scores or rankings.

## Progress dashboard

**Estimated feature implementation: 65%**  
**Production/release readiness: 31%**

These are roadmap estimates, not measured code coverage. Feature completion and release readiness are tracked separately. A feature is not marked fully complete until its backend contract, frontend integration, authorization/privacy behavior, automated tests and CI checks are verified.

| Workstream | Estimate | Current state |
|---|---:|---|
| Parent app, identity and organization context | 85% | Main shell, Nexora identity session, organization context and domain navigation implemented |
| Learn | 78% | Courses, lesson content, quizzes, progress, competencies, evidence, review and development planning implemented in code |
| Grow | 70% | Goals, journal, habits, insights, timeline, milestones and reviews implemented in code |
| Academic | 60% | Added draft/published/retired curriculum versions, version-scoped course mapping, immutable published curriculum metadata, and organization-scoped mobile management; transcript/GPA/progress consolidation to main remains pending |
| Career | 50% | Owner-controlled project sharing, organization-scoped reads and mobile consent controls implemented; career planning and matching remain |
| Research | 60% | Projects, contributions, outputs and verification workflow implemented; broader collaboration/publishing remains |
| AI | 5% | Product boundaries and navigation only; provider/model integration is not claimed |
| Cross-domain profile, evidence and governance | 65% | Learning and Career consent controls exist; profile aggregation, Research profile grants and operational controls remain |

### Completed implementation slices (code present on this recovery branch)

- Dignity parent mobile experience and domain navigation.
- Nexora Identity session integration and active organization context.
- Learn course/lesson/quiz/progress flows and modular lesson content.
- Competency taxonomy, evidence portfolio, evidence sharing/review, explicit mastery assessment, assessment history and development plans/tasks.
- Evidence-to-assessment provenance: each new mastery assessment must reference one exact verified evidence item with an active organization share; learner/outcome are derived server-side; assessment history retains the evidence reference.
- Grow goals, private journal, habits, insights, timeline, milestones and development reviews.
- Academic foundations for curriculum, course offerings, enrollment, study plans/KRS, prerequisite validation, schedules, gradebook and progress (on the Dignity recovery branch; not all slices are merged to main).\n- Curriculum version lifecycle: create draft versions, map course catalog entries, publish only non-empty versions, retire published versions, and prevent edits to published/retired version metadata or mappings. Course catalog records used by published curricula are protected from edit/archive through the Academic service.
- Career experience/project APIs and mobile flows.
- Research project/output/contribution flows and evidence verification.
- CI/workflow guardrails and product/security documentation.

### Not yet complete / not claimed

- AI provider integration and production AI governance.
- Production deployment, observability, backup/restore, load/security testing and operational runbooks.
- Full web parity for all mobile domains.
- End-to-end tests across identity → domain APIs → mobile UX.
- Production-grade private file delivery, malware scanning and retention workflows.
- Full institutional onboarding, policy configuration and reporting.
- Accessibility and device QA across supported Android/iOS devices.

## Parallel implementation policy

Every vertical slice is developed in parallel:

1. **Backend:** models/migrations, domain services, API contract, authorization, audit and regression tests.
2. **Frontend:** Expo Router screens, typed API integration, loading/empty/error states, mutation feedback and navigation.
3. **Integration:** validate API request/response contracts and privacy boundaries across both sides.
4. **Verification:** run backend CI, frontend typecheck/build, API guardrails and dependency-boundary checks.
5. **Documentation:** update this file and the relevant domain README after each completed stage.

Backend is not treated as a prerequisite phase that must finish before frontend begins. Both sides progress together against explicit contracts.

## Academic curriculum version management — implementation slice\n\n- Added `AcademicCurriculumVersion` with organization/program scope, version code, title, effective dates, notes, draft/published/retired lifecycle and publication/retirement provenance.\n- Added authenticated, permission-checked APIs to list/create versions, list/add/update/remove draft course mappings, publish, and retire versions. Every write emits an `ACADEMIC_RESOURCE_CHANGED` audit event.\n- Publishing requires at least one active course mapping. Published and retired versions cannot be edited, and their course mappings cannot be changed. Course catalog records referenced by published/retired versions cannot be edited or archived.\n- Added the `courses` resource to the organization-scoped Academic catalog API.\n- Replaced the mobile Academic landing page with a connected curriculum workspace: program selection, version creation, course mapping, publication and retirement confirmation, and loading/error/notice states.\n- API root: `/api/v1/organizations/{organization_id}/academic/curriculum-versions/`.\n- Validation status: implementation is committed to a feature branch; CI and migration checks are pending. It is not merged to `main`.\n\n## Recovery note

The previous Dignity PR #40 was closed without being merged. Its Dignity-related changes were ported onto a new branch based on the then-current `main`, preserving newer unrelated work. The recovery branch is `feat/dignity-parallel-evidence-foundation`, tracked by draft PR #42. PR #42 remains open, draft, unmerged and based on `main`; it must not be treated as integrated until reviewed and explicitly approved. CI status is always evaluated against the latest PR head.

## Latest parallel implementation slices

**Evidence → competency assessment**, **consent history & revocation governance**, and **research consent propagation** are implemented across backend tests and relevant mobile flows. The latest checked PR head `791b14f8982d4c645837c05b57242c7fe0374d79` passed all four required workflows: Backend CI, Frontend CI, Nexora API Guardrails and Dependency Boundaries.

- Backend: nullable evidence FK on assessment history for legacy compatibility; migration 0018 plus merge migration 0019; service requires the exact evidence item to be verified, non-deleted and actively shared with the assessor's organization; learner and outcome are resolved from that evidence; assessor permission and self-assessment restrictions remain enforced.
- Frontend: the evidence review queue offers a direct transition into the versioned rubric workspace; the workspace submits evidenceId rather than learnerId/outcomeKey; assessment history shows evidence provenance.
- Tests: premature assessment of pending evidence is rejected; assessment after consent withdrawal is rejected; event history stores the exact evidence reference.
- Validation: the current PR head recorded above has a successful result for all four required workflows. Any new commit requires a fresh check; these results do not automatically validate later commits.


- Backend consent governance: append-only `LearningEvidenceShareEvent` records are created transactionally when a learner shares or revokes evidence; events retain the evidence, organization, actor and timestamp. Model-level update/delete operations are rejected.
- API: `GET /api/v1/learning/evidence/shares/` returns only the authenticated learner's share history, with active/revoked state and event timeline. Existing POST/DELETE operations continue to grant and revoke organization access.
- Mobile: the Profile screen links to a Consent & Privacy Center showing organization, evidence, status, grant/revoke timestamps and event history. Revocation requires confirmation and explains that historical assessment records remain auditable.
- Regression coverage: API tests exercise share → history → revoke → history, verify another user cannot see the owner's consent records, verify revoked evidence cannot be reviewed or assessed, and verify an active share with one organization grants no review or assessment access to an unrelated organization.
- CI repair: Prayer and Qibla apps are registered in Django and their API routes are included; the migration checks include their app labels. Nexora Office chat initialization now registers event listeners before opening the realtime connection, preventing early events from arriving before handlers exist; the regression test waits for the listener before emitting.

## Next implementation stages

1. Design and implement explicit owner-controlled Career portfolio sharing: project-level grants to a selected organization, active membership validation, append-only grant/revoke audit history, and immediate revocation of future access. `visibility=unlisted` must never be treated as consent.
2. Add an organization-scoped read contract for only explicitly shared Career project fields; private experiences, unrelated projects and Grow journal/reflection content remain excluded.
3. Build the matching mobile share/revoke flow in parallel with the backend contract, including confirmation, loading/error states and consent-history visibility.
4. Extend equivalent explicit sharing only where Research outputs need profile-level visibility; verification consent remains a separate organization review permission and is not silently repurposed as public-profile consent.
5. Complete Academic ↔ Learn outcome mapping and institution-scoped learner views.
6. Add end-to-end contract tests, accessibility checks and small-device UI QA; design AI integration only after consent, context filtering, provider policy and audit boundaries are explicit.

## Latest implementation update — Research consent propagation

- Backend mapping reads now require an active `VERIFIED` research verification; revoked or rejected cases no longer make a mapped output appear as currently verified in the owner-facing competency-mapping API.
- Regression tests extend the verified-output mapping flow: after the owner withdraws consent, the verification transition succeeds and the mapping API returns an empty list. A separate Learning Journey integration test now revokes multiple active research verifications one by one and confirms each fresh journey read drops only the withdrawn verification; after the final withdrawal, no verified research evidence remains. Verification/audit records are retained.
- Career project sharing is now handled by a separate explicit organization grant. Research verification consent remains distinct from any future profile-sharing grant; no public Research profile endpoint is claimed.
- Current-head validation: commit `791b14f8982d4c645837c05b57242c7fe0374d79` passed Backend CI, Frontend CI, Nexora API Guardrails and Dependency Boundaries. New commits must be checked independently.

## Privacy and authority rules

- Personal Grow data and journals are private by default.
- Organization membership or selection does not grant access to personal evidence.
- Evidence verification does not automatically increase competency mastery.
- Mastery changes only through an explicit, authorized assessment workflow.
- AI output is advisory and must not silently change grades, attendance, KRS, enrollment or official records.
- Academic source-of-truth remains institution-authoritative; Dignity Profile is an aggregation view, not a permission bypass.

## Latest implementation update — explicit Career portfolio sharing

- Backend introduces project-scoped `CareerProjectShareGrant` records and append-only `CareerProjectShareEvent` audit events. Grant creation requires the project owner to hold an active membership in the selected active organization.
- Owner endpoints: `GET/POST /api/v1/career/projects/{project_id}/shares/` and `DELETE /api/v1/career/projects/{project_id}/shares/{grant_id}/`. Repeated share requests are idempotent while a grant is active; a later re-share after revocation creates a new grant and event history.
- Organization read endpoint: `GET /api/v1/career/organizations/{organization_id}/shared-projects/`. It requires an active organization membership and returns only explicitly granted projects with a bounded field set. A missing/inactive organization or membership returns 404.
- `private` and `unlisted` project visibility are not sharing grants. Experiences, Grow journal entries, reflection bodies and other private profile data are not included in the organization response.
- Mobile Career now reads grant history and allows the owner to share a project to the currently selected organization or revoke an active grant after confirmation. The UI does not share experiences or private Growth data.
- Regression tests cover explicit share, idempotent share, active membership, no implicit access from `unlisted`, revocation removing organization access, audit retention and cross-owner revoke isolation.
- CI initially caught a malformed import insertion and an unused service import; both were corrected. Latest validated code head `0671cd3a8d141818f60a77214641133f56e7cbc3` passed Backend CI, Frontend CI, Nexora API Guardrails and Dependency Boundaries. Dignity mobile typecheck and web typecheck/build also passed.


## Latest implementation update — Career share audit hardening

- Added a regression that attempts to update, soft-delete and hard-delete a Career project share audit event. The model rejects all three operations and the original audit event remains queryable.
- This is model-level immutability; privileged bulk ORM operations or direct database access are outside this guard and require database policy/operational controls before production.
- Latest test commit: `e28a0c864861205905d2ceb11417fd1716963d0b`. Fresh CI is pending for this head; previous green workflows do not validate this new test.
