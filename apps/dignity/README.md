# Dignity — Product & Implementation Status

Last updated: 2026-11-29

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

**Estimated feature implementation: 63%**  
**Production/release readiness: 30%**

These are roadmap estimates, not measured code coverage. Feature completion and release readiness are tracked separately. A feature is not marked fully complete until its backend contract, frontend integration, authorization/privacy behavior, automated tests and CI checks are verified.

| Workstream | Estimate | Current state |
|---|---:|---|
| Parent app, identity and organization context | 85% | Main shell, Nexora identity session, organization context and domain navigation implemented |
| Learn | 78% | Courses, lesson content, quizzes, progress, competencies, evidence, review and development planning implemented in code |
| Grow | 70% | Goals, journal, habits, insights, timeline, milestones and reviews implemented in code |
| Academic | 55% | Curriculum, offerings, enrollment, KRS/prerequisites, schedules, gradebook and progress foundations implemented in code |
| Career | 40% | Experience and project workflows implemented; deeper career planning and matching remain |
| Research | 60% | Projects, contributions, outputs and verification workflow implemented; broader collaboration/publishing remains |
| AI | 5% | Product boundaries and navigation only; provider/model integration is not claimed |
| Cross-domain profile, evidence and governance | 60% | Identity and evidence links exist; deeper aggregation, consent UX and operational controls remain |

### Completed implementation slices (code present on this recovery branch)

- Dignity parent mobile experience and domain navigation.
- Nexora Identity session integration and active organization context.
- Learn course/lesson/quiz/progress flows and modular lesson content.
- Competency taxonomy, evidence portfolio, evidence sharing/review, explicit mastery assessment, assessment history and development plans/tasks.
- Evidence-to-assessment provenance: each new mastery assessment must reference one exact verified evidence item with an active organization share; learner/outcome are derived server-side; assessment history retains the evidence reference.
- Grow goals, private journal, habits, insights, timeline, milestones and development reviews.
- Academic foundations for curriculum, course offerings, enrollment, study plans/KRS, prerequisite validation, schedules, gradebook and progress.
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

## Recovery note

The previous Dignity PR #40 was closed without being merged. Its Dignity-related changes were therefore not assumed to exist on `main`. The 204 changed paths from that implementation were ported onto a new branch based on the current `main` commit, preserving newer unrelated `main` work. This recovery branch is `feat/dignity-parallel-evidence-foundation` and is tracked by draft PR #42. The recovered tree is tracked by draft PR #42. CI must be evaluated against the latest PR head, not an earlier commit. The previous combined-head run passed backend, API guardrails and dependency-boundary checks, but failed the Nexora Office chat listener test; the listener initialization has now been corrected and a fresh frontend run is pending. PR #42 remains draft and is not merged; review and explicit approval are still required before integration into `main`.

## Latest parallel implementation slices

**Evidence → competency assessment** is implemented in backend and Expo mobile code. **Consent history & revocation governance** is implemented in code. The latest validated head `81cc8584aee4b621f71d423e6a3cfb0a1a537e85` passed Backend CI, Frontend CI, Nexora API Guardrails and Dependency Boundaries. The subsequent research-consent visibility change is awaiting its own CI run.

- Backend: nullable evidence FK on assessment history for legacy compatibility; migration 0018 plus merge migration 0019; service requires the exact evidence item to be verified, non-deleted and actively shared with the assessor's organization; learner and outcome are resolved from that evidence; assessor permission and self-assessment restrictions remain enforced.
- Frontend: the evidence review queue offers a direct transition into the versioned rubric workspace; the workspace submits evidenceId rather than learnerId/outcomeKey; assessment history shows evidence provenance.
- Tests: premature assessment of pending evidence is rejected; assessment after consent withdrawal is rejected; event history stores the exact evidence reference.
- Historical validation: Backend CI, Nexora API Guardrails, Dependency Boundaries and Frontend CI passed together on earlier commit `5b55756fd53a06e581cae02815b3ec2ae2b45402`. This is not a claim that the current PR head has passed; current-head CI is tracked separately below.


- Backend consent governance: append-only `LearningEvidenceShareEvent` records are created transactionally when a learner shares or revokes evidence; events retain the evidence, organization, actor and timestamp. Model-level update/delete operations are rejected.
- API: `GET /api/v1/learning/evidence/shares/` returns only the authenticated learner's share history, with active/revoked state and event timeline. Existing POST/DELETE operations continue to grant and revoke organization access.
- Mobile: the Profile screen links to a Consent & Privacy Center showing organization, evidence, status, grant/revoke timestamps and event history. Revocation requires confirmation and explains that historical assessment records remain auditable.
- Regression coverage: API tests exercise share → history → revoke → history, verify another user cannot see the owner's consent records, verify revoked evidence cannot be reviewed or assessed, and verify an active share with one organization grants no review or assessment access to an unrelated organization.
- CI repair: Prayer and Qibla apps are registered in Django and their API routes are included; the migration checks include their app labels. Nexora Office chat initialization now registers event listeners before opening the realtime connection, preventing early events from arriving before handlers exist; the regression test waits for the listener before emitting.

## Next implementation stages

1. Run all four workflows against the newest head containing the cross-organization evidence-isolation regression.
2. Consent revocation regression is implemented: it removes organization review access while the learner can still read the historical assessment snapshot and evidence reference.
3. Research competency mappings are now returned only while at least one verification remains active and verified; add a regression proving owner consent withdrawal removes the mapping from the owner-facing API while retaining the audit history. Growth timeline/insight contracts continue to keep journal body, gratitude, mood and habit notes out of aggregated activity.
4. Complete Academic ↔ Learn outcome mapping and institution-scoped learner views.
5. Add end-to-end contract tests, accessibility checks and small-device UI QA.
6. Design AI integration only after consent, context filtering, provider policy and audit boundaries are explicit.

## Latest implementation update — Research consent propagation

- Backend mapping reads now require an active `VERIFIED` research verification; revoked or rejected cases no longer make a mapped output appear as currently verified in the owner-facing competency-mapping API.
- Regression tests extend the verified-output mapping flow: after the owner withdraws consent, the verification transition succeeds and the mapping API returns an empty list. A separate Learning Journey integration test now revokes multiple active research verifications one by one and confirms each fresh journey read drops only the withdrawn verification; after the final withdrawal, no verified research evidence remains. Verification/audit records are retained.
- This slice deliberately does not introduce a public Career/Research profile endpoint. Career project visibility currently supports only private/unlisted states, so a cross-domain share grant and explicit profile consent contract must be designed before any public aggregation.
- Current-head CI for the mapping and journey consent-propagation changes must be checked before treating this slice as validated; earlier green workflows do not validate newer commits.

## Privacy and authority rules

- Personal Grow data and journals are private by default.
- Organization membership or selection does not grant access to personal evidence.
- Evidence verification does not automatically increase competency mastery.
- Mastery changes only through an explicit, authorized assessment workflow.
- AI output is advisory and must not silently change grades, attendance, KRS, enrollment or official records.
- Academic source-of-truth remains institution-authoritative; Dignity Profile is an aggregation view, not a permission bypass.
