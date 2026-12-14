# Dignity Course & Learning Web Migration Audit

Date: 2026-12-14
Target repository: zaynhmi47-hash/nexora-lab-studio
Target branch: main

## Verified baseline

- Dignity's Django learning domain already exists in `services/nexora-api/apps/learning/`.
- `LearningCourse`, `LearningLesson`, and ordered `LearningContentBlock` records exist. Content blocks support text, image, video, audio, document and external-link materials.
- Authenticated API routes already exist under `/api/v1/learning/`: courses, progress, lesson content, quiz, quiz completion and lesson completion.
- The API uses Firebase identity authentication and resolves the internal Nexora user.
- The mobile client already consumes these learning endpoints. Its audit documents course listing, lesson content, quiz scoring and progress as server-backed.
- The web app has Firebase Authentication and Nexora Identity / organization-provider foundations. However, the Dignity README explicitly records course, learning, community, AI Tutor and portfolio feature services as not yet migrated from demo data.

## Material gaps and risks

1. **Web course integration:** No verified web Course/Learning API adapter or end-to-end migration was found in this audit. Existing shared course types describe a richer marketplace contract than the current Django learning API returns. Do not cast the Django payload directly to the web `Course` type.
2. **Course detail contract:** The existing course-list response contains key, title, description, level and lessons. It does not expose a dedicated detail contract for instructor, category, price, rating, thumbnail, tags or marketing metadata. These fields must not be fabricated from client mock values in production.
3. **Enrollment:** The inspected learning models and routes expose per-user lesson completion/progress, but no explicit course enrollment model or enrollment endpoint was found. Enrollment must be modeled separately from official academic KRS and must be idempotent.
4. **Organization boundary:** The inspected course catalog and lesson-content views query published courses globally and authenticate the user, but do not verify an active organization membership or scope course visibility by organization. Authentication alone is not institutional authorization.
5. **Material delivery:** Lesson content currently builds file URLs from the configured Django storage backend. The mobile audit warns that local MEDIA delivery is development-only and that production needs durable private storage and signed/authenticated delivery. Do not expose private institutional files through permanent public URLs.
6. **Progress semantics:** Existing learning progress is user-level XP/streak/completion. It is not an official academic completion, grade, attendance, or KRS record. Keep these domains separate.
7. **Testing:** The next migration must add tests for anonymous access, cross-organization access, inactive/suspended membership, unpublished course/lesson/material visibility, enrollment idempotency, completion ownership and progress isolation.

## Implementation sequence

### Backend
- Add an explicit organization/course visibility policy and membership permission check; define whether a course is global, organization-owned, or organization-assigned.
- Add a course enrollment entity with unique (organization, user, course) semantics, lifecycle/status and timestamps. Keep it distinct from academic enrollment/KRS.
- Add list/detail/enroll endpoints with stable, documented serializers and pagination/filter behavior.
- Return only published lessons and published content blocks after organization authorization.
- Add course-level progress derived from lesson completion records; never let client-supplied percentages become authoritative.
- Add API tests for tenant isolation, membership state, publication state, idempotency and progress ownership.

### Web
- Add a typed authenticated learning API client that obtains a fresh Firebase ID token per request and uses the existing Nexora API base URL.
- Build a dedicated adapter from the Django learning DTOs to web view models. Keep unavailable marketplace fields nullable/absent; remove mock fallback in authenticated production flows.
- Migrate catalog, course detail, lesson/material viewer, enrollment and progress screens in that order.
- Implement loading, empty, error, access-denied and retry states. Clear cached organization-scoped data when identity or selected organization changes.
- Add tests for DTO mapping, API error handling, organization switching and route access.

## Acceptance criteria

- No production Course/Learning screen silently falls back to mock course or progress data.
- Every organization-scoped request is authorized on the server against an active membership; a client-selected organization ID never grants access.
- Course enrollment is idempotent and separate from academic KRS.
- Course and lesson progress is calculated from persisted server records.
- Unpublished courses, lessons and content blocks are never returned to learners.
- Private learning files are not exposed through permanent public URLs.
- Backend tests and web typecheck/tests pass before the migration is marked complete.

## Audit status

This commit records the verified baseline and implementation contract only. It does not claim that the web migration, enrollment workflow, organization-scoped learning authorization, or automated tests have been implemented. Those remain open implementation work.
