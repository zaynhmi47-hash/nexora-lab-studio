# Nexora Current State

Last maintained: 2026-09-20

## Repository foundation

The repository is the Nexora monorepo and currently contains the shared structure for products, Nexora Core, workers, packages, infrastructure, tooling, and documentation.

Current root areas include:

- `apps/`
- `services/`
- `packages/`
- `infrastructure/`
- `tooling/`
- `docs/`

The repository README defines the architecture as **Modular Monolith → Service-Ready** and establishes the core principles of shared foundation, explicit domain boundaries, Nexora UUID identity, provider-neutral Firebase adapters, no committed secrets, and independent product deployment.

## Known architecture baseline

Existing documentation establishes:

- frontend/backend physical separation;
- Django/DRF Nexora Core under `services/nexora-api/`;
- workers under `services/workers/`;
- Firebase and Google Cloud configuration under `infrastructure/`;
- shared frontend/platform packages under `packages/`.

## Historical Nexora Core implementation context

The broader Nexora backend work has established the following intended baseline and should be verified against the actual repository implementation before changing it:

- core UUID/timestamp/soft-delete/auditable model foundations;
- soft-delete/restore/active/deleted behavior;
- correlation IDs and `X-Request-ID` compatibility;
- context cleanup;
- exception hierarchy and response helpers;
- bounded page pagination;
- validators and logging filters;
- DRF configuration;
- health checks and foundational tests;
- provider-neutral ports/value objects/exceptions/contract tests;
- Firebase integration behind `infrastructure/firebase/` with lazy initialization;
- identity application with provider-account linking;
- NEXORA UUID as the internal identity anchor;
- Firebase subject/UID kept as an external provider identifier;
- no password ownership in Nexora Core when Firebase Authentication is used.

These points are context, not permission to assume files or implementations exist. Codex must inspect the repository before modifying any of them.

## Next expected platform direction

The planned sequence includes strengthening authorization/RBAC, audit/security review, and subsequent platform phases. The exact phase status must be verified from code, tests, commits, and documentation before implementation.

## State maintenance rule

Whenever a task changes architecture, security foundations, identity, provider integrations, deployment boundaries, or major product structure, update this file with the new verified state.


## Local backend Control Plane

Verified on 2026-09-20:

- Added `apps.control_plane` to Nexora Core.
- Added development-only `/ops/` dashboard and `/ops/snapshot/` JSON endpoint.
- Dashboard dynamically inventories Django API routes, reports database/Firebase configuration status, lists core/domain services, and displays bounded recent request telemetry.
- Telemetry stores only method, path, status code, and duration in process memory; no request bodies or credentials are recorded.
- Control Plane is disabled when `DEBUG=False`.
- Architectural decision recorded in `docs/decisions/ADR-local-control-plane.md`.


## Security hardening — verified implementation

The backend default DRF policy is now deny-by-default:

- Firebase bearer-token authentication is the default authentication class.
- `AuthenticatedNexoraUserPermission` is the default permission class.
- Public endpoints must explicitly opt out/declare public access.
- Existing health/liveness endpoints retain explicit public behavior.
- The Control Plane remains DEBUG-only and does not inherit production API access.
- Focused tests cover the default authentication/permission policy and public health behavior.
\n## Learning gamification integration — verified on 2026-09-20\n\n- `apps.gamification` is registered in Django `INSTALLED_APPS`.\n- Gamification API is exposed under `/api/v1/gamification/`.\n- Control Center application registry includes the gamification platform service.\n- Learning quiz completion now returns the XP actually recorded by the gamification ledger.\n- Gamification migrations already exist and are now discoverable by Django migration tooling.\n
## Architecture audit — verified 2026-09-25

The repository was audited against the root AGENTS contract, .codex project rules, product AGENT files, and the current backend tree.

Verified inventory:
- 30 directories currently exist under apps/.
- 28 product AGENT files were previously documented.
- apps/nexora-muslim/ is an active Expo product and now has a dedicated AGENT contract.
- apps/nexora-business/ is an empty/reserved placeholder and is explicitly prevented from duplicating Nexora Business Suite.
- apps/nexora-health-ai/ is not present in the current repository inventory and is not treated as an active app.

Verified backend inventory includes shared/core foundations plus identity, organizations, access, capabilities, products, learning, gamification, finance and Islamic-domain applications including quran, prayer, qibla, dhikr, dua, fasting, zakat, umrah, places, reminders, ramadan and tajwid.

Verified security baseline:
- DRF defaults to Firebase bearer authentication and authenticated Nexora user permission.
- Public endpoints require explicit public permission behavior.
- NexoraUser is the internal identity model and Firebase/provider subjects are linked through provider accounts.
- UUID/timestamp/soft-delete/audit foundations are present through AuditableBaseModel.
- Firebase integration is isolated under infrastructure/firebase.
- Storage ports exist under infrastructure/storage.

Verified finance baseline:
- Finance transactions are organization-scoped.
- Transaction amounts use integer minor units.
- Initial contract currently restricts transaction currency to IDR.
- Active idempotency keys are unique per organization.
- Finance transactions reject hard deletion.

Architecture boundaries were hardened for Social vs Dating Professional, Nexora AI vs AI Agent Business, Core AI Gateway, Core/Cloud storage, Creator vs Social/Portfolio, and Business Suite vs specialized business domains.

No application runtime code was changed by this audit. Test execution was not performed through the GitHub connector, so this audit does not claim a fresh local test pass.



## Dating Social Professional — verified implementation baseline on 2026-09-26

- Product owner exists at `apps/dating-social-professional/AGENT.md`.
- Mobile foundation exists at `apps/dating-social-professional/mobile/` targeting Expo SDK 57 / React Native 0.86 / Expo Router 57.
- Backend domain exists at `services/nexora-api/apps/dating_social_professional/` and is registered in Django.
- Initial API contract exposes authenticated discovery and swipe endpoints under `/api/v1/dating/`.
- Initial persistence covers dating profiles, swipes and mutual matches.
- Swipe actor/target pairs are database-unique and the service handles repeated requests idempotently.
- Reciprocal likes create a deterministic match pair.
- Tests were added for idempotency, mutual matching and self-swipe rejection.
- ADR recorded at `docs/decisions/ADR-dating-social-professional-domain.md`.
- This branch does not claim a fresh local test/typecheck pass through the GitHub connector; execution must still be performed in the development environment.

## Dating safety lifecycle update — 2026-11-05

- Added an idempotent backend unblock operation for the authenticated account.
- Added `GET /api/v1/dating/blocks/` to return the caller's own block list with minimal profile presentation fields.
- Added `DELETE /api/v1/dating/blocks/?target_user_id=<uuid>` to remove a caller-created block.
- Unblocking deliberately does not reactivate a prior match or conversation; users must establish a new mutual like to match again.
- Added a regression test covering block creation, match deactivation, unblock idempotency, and no automatic match reactivation.
- Code is committed to `main`; tests have not been executed in this environment and must be run in Codespaces/CI before treating this slice as verified.


## Dating Moments — first backend vertical slice (2026-11-05)

- Added `DatingMoment` with text caption, optional media URL, public/private visibility, UUID/audit timestamps, and feed/author indexes.
- Added authenticated `GET/POST/DELETE /api/v1/dating/moments/`. Creation requires a dating profile with birth date and enforces age 18+; deletion is owner-only and uses the shared soft-delete base model.
- Public feed excludes inactive authors and both directions of block relationships. Private moments are visible only to their author.
- Media is represented by an optional URL in this first slice; upload moderation, reactions, comments, ranking, and media processing remain later phases.
- Added focused API coverage for create/feed/private visibility/owner-only delete. Tests and migrations have not been executed in this remote editing session.


## Dating Moments — mobile first slice (2026-11-05)

- Added `app/(app)/moments.tsx` with authenticated feed query, pull-to-refresh, text composer, public/private visibility, optional media URL field, and owner-only delete action.
- Added `DatingMoment` API client contracts and query mutations; registered Moments in the app tab navigation.
- Media upload/playback, reactions, comments, cursor pagination, and moderation UX remain follow-up work. Mobile typecheck and backend tests have not been executed in this remote editing session.


## Dating Moments — Social Interaction Engine (2026-11-05)

- Added per-account Moment reactions with an active-row uniqueness constraint; repeated like requests are idempotent and unlike uses soft deletion.
- Added top-level comments and one-level replies. Replies must reference a top-level comment on the same Moment.
- Read/write interactions require an active account, a visible Moment, no block relationship, and an adult dating profile for creating likes/comments.
- Comment deletion is owner-only and soft-deleted. Interaction endpoints are rate-limited using the existing dating action throttle.
- API routes: `POST/DELETE /api/v1/dating/moments/<moment_id>/reactions/` and `GET/POST/DELETE /api/v1/dating/moments/<moment_id>/comments/`.
- Added focused regression tests for idempotent reactions, soft unlike, comment/reply creation, and cross-Moment reply rejection. Tests/migrations remain unexecuted in the remote editing session.


## Dating Moments — mobile interaction API contract (2026-11-05)

- Added typed mobile API methods for like/unlike and comment list/create/delete, alongside the existing Moments feed/create/delete methods.
- Feed contract now includes `like_count`, `comment_count`, and `is_liked_by_me`; the backend computes these using filtered aggregates and an existence query.
- The Moments screen has not yet been updated with visible like/comment controls or thread UI. Mobile typecheck and backend tests/migrations remain unexecuted.


## Dating Moments — interaction UI (2026-11-05)

- Updated the existing Moments screen with like/unlike actions, like/comment counters, on-demand comment threads, top-level comment composer, and one-level reply composer.
- Added pending, loading, empty, retry, and error handling for interactions. Feed and thread queries are invalidated after successful writes to keep counts and thread content fresh.
- Comment deletion and reporting controls are intentionally not exposed in this UI slice; moderation/ownership mapping is a follow-up.
- Mobile typecheck and backend test/migration execution have not been performed in this remote GitHub editing session.


## Dating Moments — social notifications and reporting (2026-11-05)

- Added the `social` notification type and migration `0013_notification_social_type`.
- A newly-created like or comment now creates an in-app notification for the Moment owner; repeated idempotent likes do not create duplicate notifications, and self-interactions do not notify the author.
- Notifications include structured `momentId`, `actorId`, action, and optional `commentId` metadata. The existing notification feed can display these records.
- Added `POST /api/v1/dating/moments/<moment_id>/report/`, reusing the existing DatingSafetyService and DatingReport pipeline rather than introducing a parallel moderation store.
- Mobile now exposes a Moment report action with reason selection and routes social notification taps to the Moments feed.
- Tightened interaction visibility to exclude soft-deleted Moments, comments, replies, and inactive comment authors. Comment payloads include `is_own` for ownership-aware UI.
- Added regression coverage for social notifications and Moment reports. Migration execution, backend tests, mobile typecheck, and end-to-end behavior still need verification in Codespaces/CI. Push delivery is not implemented by this in-app notification slice.


## Dating Moments — direct media upload (2026-11-05)

- Extended `DatingMoment` with provider-neutral `storage_key` and `media_type` metadata; legacy `media_url` remains supported.
- Added migration `0014_dating_moment_media_storage`.
- `POST /api/v1/dating/moments/` now accepts either JSON with a legacy `media_url`, or multipart form data with `caption`, `visibility`, and `file`.
- Uploads are stored through the existing `ObjectStorageProvider` port and Firebase Storage adapter in the `dating/moments` namespace. Firebase SDK usage remains behind the infrastructure adapter.
- Server-side validation checks declared MIME type, file size, and file signature. Current limits: images JPEG/PNG/WebP up to 10 MB; videos MP4/MOV/WebM up to 100 MB.
- Feed serialization generates short-lived signed read URLs. Owner deletion soft-deletes the Moment and attempts to delete its stored object.
- Mobile composer now uses Expo Image Picker for photo/video selection and submits multipart uploads; feed renders image media and a video media card.
- Added backend tests for successful image storage and MIME/signature mismatch rejection.
- Not yet implemented/verified: video transcoding, thumbnail generation, playback UI, automated content moderation, background orphan cleanup, plan-based quotas, push notifications, and local test/typecheck/migration execution. These remain explicit follow-up work; do not treat this media slice as fully production-verified.


## Dating Moments — Video Experience Engine (2026-11-05)

- Added SDK 57-compatible `expo-video ~57.0.5` for native inline playback of uploaded Moment videos. Players loop, use local video caching, and start muted; native playback controls remain available.
- Added SDK 57-compatible `expo-image-manipulator ~57.0.21`; selected photos are resized to a maximum width of 1600 px and JPEG-compressed at 0.78 quality before upload.
- Mobile picker rejects videos over 60 seconds or over 100 MB before upload. Server continues enforcing the 100 MB video limit.
- Corrected backend binary signature validation to compare real JPEG/PNG/WebM byte sequences. Updated the valid JPEG upload test fixture to use actual signature bytes.
- Not yet implemented: server-side video transcoding/adaptive streaming, persistent thumbnail generation and storage, automated content moderation/quarantine, visibility-aware autoplay/pause for scrolling feeds, video metadata verification on server, and device-level runtime tests. The current player is user-initiated with native controls; it is not an autoplay Reels feed.
- Dependency versions are aligned to Expo SDK 57 per the Expo SDK 57 reference. A new native development build is required after adding native Expo modules; run `pnpm exec expo install --check` (or `npx expo install --check`) and the mobile typecheck in Codespaces before release.


## Dating Moments — media safety and human moderation pipeline (2026-11-05)

- Added `moderation_status` (`pending`, `approved`, `rejected`), reviewer identity, review timestamp, and optional reviewer reason to `DatingMoment`.
- Migration `0015_dating_moment_moderation` preserves existing content as approved; newly-created Moments through the API are explicitly queued as pending.
- Public feed results are restricted to approved public Moments. Authors can still see their own Moments, including pending/rejected states and moderation reason.
- Other users cannot react to, comment on, or report a Moment until it is approved; existing visibility, block, and active-account checks remain in place.
- Added a protected human review queue and approve/reject endpoint under `/api/v1/dating/moderation/moments/`.
- Moderator access uses the explicit `DATING_MOMENT_MODERATOR_USER_IDS` settings allowlist. It is empty by default; production operators must configure authorized Nexora user UUIDs before any reviewer can access the queue.
- This is a human moderation workflow only. Automated AI moderation, background processing, quarantine storage, thumbnail generation, video transcoding, and provider integration are not implemented or claimed.
- Added tests for pending-feed visibility, pending upload state, allowlisted review, approval metadata, and interaction blocking. Tests and migrations have not been executed in this remote GitHub editing session.

- Mobile Moments now types moderation state and displays a pending-review or rejection message to the author; successful submission explains that the post will not appear publicly until approved.
- No staff moderation screen is included yet; reviewers use the protected API until the internal moderation UI is implemented.


## Dating Moments — durable media thumbnail worker (2026-11-05)

- Added DatingMoment.thumbnail_key and durable one-to-one DatingMomentMediaJob records with queued, processing, completed, and failed states, attempt count, retry time, worker lease, and error detail.
- New uploaded media creates a queued job in the same database transaction as its Moment record. Legacy URL-only Moments do not create a processing job.
- Added DatingMomentMediaProcessor: images are EXIF-oriented, resized to a maximum 640×640, and stored as optimized JPEG thumbnails in dating/moment-thumbnails. Videos use FFmpeg to extract a representative frame at one second; the original video remains unchanged.
- Added process_pending_media_jobs() and the Django command `python manage.py run_moment_media_worker --limit 20`. The worker claims jobs with row locks, recovers stale processing leases after 15 minutes, retries failures with exponential backoff, and marks jobs failed after the configured attempt limit.
- Added Pillow to backend requirements. Video thumbnail jobs require FFmpeg installed on the worker image; missing FFmpeg is recorded as a retryable job error. No transcoding or adaptive streaming is included.
- Thumbnail URLs are generated as short-lived signed storage references by the Moment serializer when a thumbnail exists.
- Added unit tests for image thumbnail dimensions/format, invalid image rejection, and storage upload/reference persistence.
- Deployment: install backend requirements, install FFmpeg in the worker container, then schedule `python manage.py run_moment_media_worker --limit 50` periodically (for example, once per minute). Run one worker command instance per scheduler tick; database row locks coordinate concurrent workers on PostgreSQL.
- Tests and migrations have not been executed in this remote GitHub editing session. Automated AI content moderation is not active; the existing human approval gate remains authoritative.

- Mobile Moments now accepts the optional `thumbnail_url` field and renders generated video thumbnails above the video player; composer guidance explains thumbnail processing and the human review gate.


## Dating Moments — provider-neutral AI moderation integration layer (2026-11-05)

- Added `DatingMomentModerationJob` and migration `0017_dating_moment_ai_moderation`. New Moments enqueue both media processing (when uploaded media exists) and AI risk assessment in the same database transaction.
- Added provider-neutral contracts under `infrastructure/moderation/ports/`: `ContentModerationRequest`, `ContentModerationAssessment`, and `ContentModerationProvider`. The request supplies caption, media type, and private object references for the original media and optional thumbnail; provider adapters own any provider-specific fetch/upload logic.
- Added configurable adapter loading via `DATING_MOMENT_MODERATION_PROVIDER` (Django import path to a provider factory). Empty configuration means AI assessment is disabled; no vendor SDK, credentials, or AI service is falsely assumed to exist.
- Added `process_pending_moderation_jobs()` and management command `python manage.py run_moment_moderation_worker --limit 20`. Jobs use PostgreSQL row locks, stale lease recovery, bounded retries, and persisted provider/action/confidence/categories/explanation metadata.
- AI results are recommendations only (`approve`, `reject`, `review`). The worker intentionally never changes `DatingMoment.moderation_status`; only the allowlisted human moderation endpoint can approve or reject content. Provider failures leave content pending and retry or fail the assessment job without publishing it.
- The human review queue now includes the latest AI assessment details. Reviewer decision fields on the Moment remain the authoritative publication state.
- Added tests for enqueueing, provider recommendations, provider failure handling, and the invariant that AI cannot publish or reject content. Tests and migrations have not been executed in this remote GitHub editing session.
- Configure a real adapter factory and its secret references in the deployment environment before scheduling the moderation worker. Review provider retention/training terms and data-processing region before sending user-generated content to any external provider. Do not put API keys in source control.


## Dating Social — Nexora Trust & Safety Center (2026-11-05)

- Extended DatingReport with lifecycle states (open, investigating, action_taken, dismissed), priorities (low, normal, high, urgent), assignment, reviewer, review timestamp, and resolution note. Existing reports migrate to open / normal.
- Added DatingModerationAppeal (one appeal per rejected Moment) and DatingSafetyAuditEvent for report creation/triage, human Moment decisions, and appeal decisions. Report creation and its audit event are atomic.
- Added allowlisted moderator APIs:
  - GET /api/v1/dating/moderation/overview/ — report, pending Moment, failed AI assessment, and appeal counts.
  - GET /api/v1/dating/moderation/reports/ and PATCH /api/v1/dating/moderation/reports/<report_id>/ — report triage, priority, assignment, and resolution. Queue ordering is urgent, high, normal, then low.
  - GET /api/v1/dating/moderation/appeals/ and PATCH /api/v1/dating/moderation/appeals/<appeal_id>/ — second-level human appeal review.
  - GET /api/v1/dating/moderation/audit/ — moderator-only audit feed.
  - POST /api/v1/dating/moments/<moment_id>/appeal/ and GET /api/v1/dating/my-appeals/ — author appeal submission and status tracking.
- Accepting an appeal changes the Moment to approved and records the reviewing moderator; rejecting an appeal leaves the Moment rejected. Only the author of a rejected Moment can appeal, and an appeal can be submitted once.
- Moderator routes use the existing DATING_MOMENT_MODERATOR_USER_IDS allowlist and active-account permission. No public API exposes report or appeal queues.
- This phase adds casework and auditability, not automatic account sanctions. Any account restriction still requires a separately designed enforcement policy and integration with authentication/session enforcement.
- Added tests for report triage/audit, appeal submission/review, and ownership restrictions. Tests and migration have not been executed in this remote GitHub editing session.
- Apply migrations with python manage.py migrate. Configure DATING_MOMENT_MODERATOR_USER_IDS before using moderator endpoints.


## Dating Social — Account Protection & Reputation Engine foundation (2026-11-05)

- Added DatingAccountRiskProfile and DatingAccountSecurityEvent with migration 0019_dating_account_risk.py.
- Risk policy dating-risk-v1 is explainable and conservative: only moderator-resolved reports with status action_taken contribute report points (20 each, maximum 3); one urgent confirmed report adds 10; distinct user blocks contribute 2 each up to 10 blockers; final score is capped at 80.
- Risk bands: low 0-19, medium 20-39, high 40-64, critical 65-80. Signals and policy version are persisted for review.
- Added recalculate_account_risk() service, moderator endpoints GET /api/v1/dating/moderation/accounts/risk/ and POST /api/v1/dating/moderation/accounts/<user_id>/risk/recalculate/, plus GET /api/v1/dating/account/security/ for the signed-in account's limited security summary.
- Trust & Safety overview now counts high and critical risk profiles. Moderator endpoints reuse active-user permission and DATING_MOMENT_MODERATOR_USER_IDS allowlist.
- No automatic warnings, suspensions, bans, or public reputation badges are issued. Unreviewed reports are not scored; blocks are weak signals and the model is private to moderators. Account status enforcement is deliberately deferred until a separately reviewed policy and session/token revocation mechanism exist.
- Added tests for ignoring unreviewed reports, transparent scoring, caps, and idempotent profile updates. Tests and migration have not been run in this remote GitHub editing session.
- Apply with python manage.py migrate. Recalculate existing accounts only through the moderator endpoint; no bulk backfill is triggered automatically.


## Nexora Identity Security & Device Management foundation (2026-11-05)

- Added identity models IdentityDevice and IdentityLoginEvent with migration identity 0002_device_security.py.
- Device identifiers are client-generated opaque values; the API stores only a salted HMAC-SHA256 fingerprint keyed by Django SECRET_KEY. Raw identifiers are never persisted or returned. Device metadata is limited to user-provided label and platform; no raw IP, geolocation, advertising ID, or device fingerprint collection is implemented.
- Added authenticated endpoints under /api/v1/identity/:
  - GET/POST devices/ (list and register current user's devices)
  - GET login-history/ (privacy-safe recent activity, capped at 100)
  - POST devices/<device_id>/trust/ (requires Firebase auth_time within the last 10 minutes)
  - POST devices/<device_id>/revoke/
  - POST sessions/revoke-all/
- Firebase ID token verification now calls verify_id_token(check_revoked=True), so tokens issued before Firebase refresh-token revocation are rejected on subsequent authenticated requests.
- Firebase Admin adapter already supported revoke_session(); device revocation currently invokes Firebase revoke_refresh_tokens for the linked provider subject. Firebase revocation is account-wide, not per-device: all Firebase sessions for that account must sign in again. This is explicitly reflected in the API response. If provider revocation fails, local device state is not changed.
- Device registration is an authenticated client action after sign-in. Mobile/web clients still need to generate and securely persist a random opaque device ID, then call POST devices/. Device trust is not automatic and requires recent Firebase reauthentication. The trust flag is currently an audit/registry state, not an MFA bypass or access-control grant.
- Added tests for hashed identifiers, device registration, ownership-scoped listing, trusted-device reauthentication, revoked token verification, account-wide revocation, and provider failure behavior.
- Not implemented in this phase: per-device token revocation (not supported by current Firebase token model), MFA enrollment/challenge UX, suspicious-login location analysis, password reset/recovery flows, and client-side device registration UI.
- Apply migration with python manage.py migrate. Tests and migrations have not been run in the remote GitHub editing session.

- Login history is also populated by the Firebase authentication backend: verified Firebase `auth_time` values create one `login_verified` event per sign-in time, with an optional association to a registered device supplied via `X-Nexora-Device-ID`. Device registration/seen and trust/revocation actions are separate auditable events. This records a verified provider sign-in, not a geo-location or IP-based login inference.
- Identity migrations now include `0003_login_verified_event.py`. Clients should send the same opaque device ID in `X-Nexora-Device-ID` on authenticated API calls after registering the device.

## Dignity learning quiz security — 2026-11-15

- Fixed the authenticated learning quiz read endpoint so pre-attempt responses include only question ID, lesson ID, prompt, and options.
- Removed `correctOptionIndex` and `explanation` from the pre-attempt payload; answer evaluation remains server-side in `LearningService.complete_quiz`.
- Added an API regression test proving the answer key and explanation are not returned to an authenticated learner.
- Expanded Backend CI to lint and run the learning service/API tests. The migration drift check remains scoped to its pre-existing domains because the learning/gamification migrations currently report unrelated `deleted_at` drift.
- This change has been committed to `fix/dignity-quiz-answer-key-security`; execution of the test suite must still be confirmed by CI before merge.

## Dignity mobile Nexora Identity integration — 2026-11-16

- Added Firebase email/password sign-in, registration, password-reset and sign-out behind the provider-neutral AuthPort.
- Firebase Auth configuration and SDK initialization are lazy, so missing public environment values no longer crash module import; the app exposes an unavailable auth state with setup guidance.
- Firebase ID-token changes resolve the backend session again; Dignity consumes the Nexora UUID returned by GET /api/v1/identity/session/.
- Corrected the client route to the actual Django URL mount: /api/v1/identity/session/ (Django mounts api/v1 below /api/).
- Added a mobile sign-in/register screen and route guards for the tab navigator.
- Added the Dignity mobile TypeScript check to Frontend CI.
- The Dignity Web auth flow remains demo/local-storage based and is not yet integrated; organization membership and server-side Dignity role authorization are also still pending.
- Validation is pending the new GitHub Actions run. Firebase project settings and a reachable API URL must be supplied in the local Expo environment before runtime sign-in can be exercised.


## Nexora Office mobile Control Center — Security Center slice (2026-12-09)

Verified in source and committed directly to `main`:

- Nexora Office's supported client is `apps/nexora-office/mobile` using Expo Router and React Native; the prior web client is legacy.
- Added owner-only operator inventory and role/status management mobile APIs and UI. Role/status changes reuse Control Plane audit services and last-active-owner protection.
- Added `GET /api/v1/control-center/security/`, protected by the existing Control Plane `security.read` permission.
- Security Center reuses existing `IdentityLoginEvent` and `IdentityDevice` records. It does not create a duplicate login or device store.
- Security API returns up to 100 login events and 100 devices, with no-store responses. It omits raw device fingerprint hashes, provider claims/auth_time, IP addresses, and inferred locations.
- Mobile Security Center is read-only. Existing Firebase session revocation is account-wide, not per-device; no misleading per-device revoke control is exposed.
- Added tests for unauthenticated access, RBAC denial, bounded security data, response privacy, and invalid limits.
- Backend CI / API Guardrails and the new Nexora Office mobile typecheck must pass before treating this slice as CI-verified. The GitHub remote editing session does not itself execute local Django or Expo tests.


## Nexora Office — Audit Explorer implementation

- Added `GET /api/v1/control-center/audit/` guarded by enabled principal + `audit.read`.
- Reused immutable `ControlPlaneAuditEvent`; no duplicate audit store or migration.
- Added bounded pagination, event type/outcome/actor/target/time filters and no-store responses.
- Metadata is serialized only through a strict allowlist; raw metadata and correlation IDs are not returned.
- Added Expo mobile Audit tab/screen, typed API client, backend authorization/filter/redaction tests and docs.
- Latest implementation commits are on `main`; GitHub Actions/check status for the latest SHA was not returned by the repository status API, so CI remains unverified.


## Nexora Office — Operations Monitoring & Alert Center

- Added `GET /api/v1/control-center/operations/` guarded by enabled principal + `services.read`.
- Aggregates existing database, Firebase configuration and API route inventory diagnostics.
- Derives critical/warning alerts for unavailable/degraded checks and failed Control Plane audit events in the last 24 hours.
- Added mobile Operations tab/screen, typed API client, backend permission/alert/redaction tests and documentation.
- No duplicate alert model, migration, automated remediation or push-notification pipeline was introduced. Firebase remains configuration-only; API status is route-inventory based.
- CI verification for this change must be checked against the resulting commit; do not infer a pass from a missing workflow result.


### Operations Monitoring verification

- Backend CI run `48202231425` (commit `8eac8cfacc86437635fa5e33626c52ad90d94f67`): passed, including Django checks, migration consistency, migration apply, Ruff and pytest.
- Nexora API Guardrails run `48202231330`: passed, including Control Plane and feature-domain regression tests.
- Dependency Boundaries run `48202231497`: passed.
- Frontend CI run `48202059130`: passed; Nexora Office mobile typecheck and all other configured workspace typechecks completed successfully.

## Nexora Office — Ecosystem Integration Monitoring (2026-12-09)

- Added `GET /api/v1/control-center/integrations/` using existing `services.read` authorization and no-store responses.
- Reused the existing application registry and Django route inventory; each app status is explicitly route-registration evidence, not uptime.
- Added Firebase configuration status using the existing diagnostic; no network health probe or secrets are exposed.
- Added Expo mobile Integrations tab, typed API contract, RBAC and response-contract tests.
- Audit found no central cross-app sync-job ledger. The API explicitly reports `not_instrumented`; sync failures are not represented as zero.
- No migration or duplicate registry was added. CI verification is pending for the new commit.

## Nexora Office — Background Job Monitoring (2026-12-09)

- Audited the backend: no Celery/Redis or shared worker service exists. Existing durable job queues are owned by Nexverse and Day-Date domains and use Django models + management-command workers.
- Added `apps/control_plane/job_monitoring.py` as a read-only aggregator over seven existing queues; no duplicate queue model or migration.
- Added `GET /api/v1/control-center/jobs/` with enabled-principal + `services.read` authorization and no-store behavior.
- Integrated failed jobs, stale processing leases and overdue backlog into the Operations Alert Center.
- Added Expo mobile Jobs tab and a background-job failure metric on Operations. Error strings, fencing tokens, object keys and user payloads remain hidden.
- Cross-app data sync itself remains uninstrumented; current monitoring covers registered background processing queues only.
- Verification: Backend CI run `48206556613` passed on backend commit `cda35333f904f33f5c797265c6ba481c0fafb963`; Nexora API Guardrails run `48206556532` passed on the same commit; Frontend CI run `48206747118` passed on frontend commit `4a4d592f66b0f115688d86df0b501386991995f5` (including Nexora Office mobile typecheck); Dependency Boundaries run `48206763501` passed on documentation/current-state commit `6ebde8dc3bc68de73c6ebf8b7421946ed33922a8`.


## Nexora Office — Worker Execution Heartbeats (2026-12-09)

- Added `ControlPlaneWorkerHeartbeat` and migration `0008_controlplaneworkerheartbeat` for execution telemetry; no generic job queue or Celery dependency was introduced.
- Added `worker_monitoring.py` to record command start, completion, success/failure, run count and exception class.
- Instrumented six existing Nexverse and Day-Date management-command entrypoints (asset processing, manuscript extraction, Moment media, Moment moderation, push delivery, date reminders).
- Extended the existing `/control-center/jobs/` API and Expo Jobs screen with worker/scheduler execution state; host/instance identifiers and raw error text are not exposed.
- The telemetry does not prove process liveness between batches. The repository does not define production schedule intervals, so missed-schedule detection is explicitly not claimed.
- Backend CI, API Guardrails, Frontend CI and Dependency Boundaries must be verified against the latest `main` SHA before this stage is considered complete.

### Worker Execution Heartbeat verification

- Backend CI run `48270470576` passed on commit `5c6682b028dca087a601c6de746eb34b28e33f59`, including Django checks, migration consistency/apply, Ruff and pytest.
- Nexora API Guardrails run `48270470749` passed on the same commit.
- Dependency Boundaries run `48270470785` passed on the same commit.
- Frontend CI run `48270290896` passed on commit `774f32bcbb626bfb495933f48454ce080cfc830c`; the Nexora Office mobile typecheck completed successfully.
- Day-Date Date Planner CI run `48270432252` passed on commit `49563a5e21c9a7fb713f637907b7fc65ef5f9971`.
- Frontend code was not changed after the successful frontend run; later commits changed backend command instrumentation/monitoring and documentation.

## Nexora Office — Scheduler Reliability Monitoring (2026-12-09)

- Audited the repository for production scheduler definitions; no cron, Celery Beat, Kubernetes CronJob, systemd timer, or equivalent deployment schedule was found. The implementation does not invent a production cadence or provision scheduler processes.
- Added `apps/control_plane/schedule_monitoring.py` for the registered Day-Date push-delivery and date-reminder commands.
- The Jobs API now returns configured interval, grace period, last execution, next expected due time, lateness, and explicit states: `unconfigured`, `invalid_config`, `awaiting_first_run`, `on_schedule`, `overdue`, and `failed`.
- Added environment settings `NEXORA_SCHEDULE_DAY_DATE_PUSH_DELIVERY_SECONDS`, `NEXORA_SCHEDULE_DAY_DATE_REMINDER_SECONDS`, and `NEXORA_SCHEDULE_GRACE_SECONDS` (default 60 seconds). Intervals must match the actual production scheduler configuration.
- Operations Alert Center now receives scheduler overdue, failed-execution and invalid-configuration alerts. Nexora Office Jobs and Operations screens display schedule health and setup status.
- Missing interval configuration is never reported as a missed run. Configured schedules with no execution history remain `awaiting_first_run` until the first run is recorded.
- Backend CI run `48271545616` passed on backend commit `e81515c4534331e6c5d2a31c0009a9ac870303c2`, including Django checks, migration consistency/apply, Ruff and tests.
- Nexora API Guardrails run `48271545327` passed on the same backend commit, including Control Plane and feature-domain regression tests.
- Dependency Boundaries run `48271555276` passed on commit `cd74f5960c8da0ad14c8e608d045a5be954f089d`.
- Frontend CI run `48271754724` and Dependency Boundaries run `48271754525` were triggered for the final Nexora Office UI update on commit `c2a20f12d1da0fbbd05c48ac167689389dc5bd16`; final completion is pending at documentation time.


## Nexora Office — Cross-App Sync Workflow Discovery (2026-12-09)

- Audited existing synchronization-like code paths before introducing a shared ledger.
- Added `apps/control_plane/sync_discovery.py` as a static evidence catalogue surfaced through the existing permission-gated Integrations API.
- Catalogued four observed workflows: learning-domain reconciliation into GamificationActivity (same-backend database reconciliation), Nexverse creator asset upload (Django resumable endpoint with Firebase Storage fallback), Nexora Muslim prayer reminder rescheduling (device-local notifications), and Dating Date Planner calendar synchronization (device-local calendar).
- Explicitly classified these as non-cross-app transfer flows. The API returns `sync_monitoring.status=discovery_only` and `metrics_available=false`; it does not report runtime success/failure counts.
- Updated the Expo Integrations screen to show workflow source, target, evidence and classification. No universal ledger, migration, retry mechanism or new telemetry was added because no approved cross-app sync contract/source of truth was identified.
- Fixed the Nexora Office Operations DTO to include the existing `awaiting_first_run` scheduler state, addressing the TypeScript failure in Frontend CI run `48271754724`.
- Backend/frontend CI must be verified against the new commits before this slice is marked complete.


## Nexora Office — Nexverse Upload Lifecycle Monitoring (2026-12-09)

- Added apps/control_plane/nexverse_upload_monitoring.py, a read-only aggregation over existing NexverseUploadSession records and processing-job lease data. No new model, migration or queue was added.
- Added GET /api/v1/control-center/uploads/ with the existing enabled-operator and services.read authorization boundary and no-store response behavior.
- Added tests for permission denial and response redaction. The response does not expose filenames, storage paths, raw processing errors or resumable provider credentials.
- Added the Nexora Office Expo Router Uploads tab and typed API client. It displays lifecycle state counts, expiry/lease alerts and sanitized recent failures.
- Transfer progress is deliberately not estimated for Firebase client-side fallback uploads. The current monitoring is database lifecycle telemetry, not an external Storage probe or proof of publication.
- No dashboard retry, cancellation, deletion or publication action was added.


## Nexora Office — Upload Transfer Progress & Recovery Visibility (2026-12-09)

- Extended the existing upload monitoring snapshot with provider-acknowledged resumable byte progress, bounded session details and all-session aggregate counts.
- Added explicit separation between transfer progress and asset-processing failure counts.
- Extended the Expo Router Uploads tab with progress bars, acknowledged/expected byte counts and fallback visibility limits.
- Added a backend regression test proving offset-derived percentage and redaction of provider bearer credentials, filenames and processing errors.
- No schema migration, new queue, provider probe, retry/cancel action or automatic recovery was introduced. Live provider reconciliation remains in the creator upload status endpoint.


## Nexora Office — Upload Failure Incidents & Controlled Reconciliation (2026-12-09)

- Added append-only audit event types for resumable transfer failures and operator reconciliation.
- Captured sanitized provider failures from resumable start, status reconciliation and chunk transfer endpoints.
- Added permission-gated POST /api/v1/control-center/uploads/{session_id}/reconcile/ requiring operations.manage. It refreshes provider offset only and leaves the upload lifecycle status unchanged.
- Added a recent transfer incident list and a controlled reconciliation action in the Expo Router Uploads tab.
- Added migration 0009 for audit event choices; no new incident table, queue, retry worker or automatic retry path.


## Nexora Office — Operator Action Idempotency & Audit Trail (2026-12-09)

- Added `ControlPlaneOperatorAction` with a unique operator/key-digest constraint and request fingerprint. The raw idempotency key is not stored.
- Added migrations `0010_controlplaneoperatoraction` and `0011_upload_recovery_idempotency_audit`.
- Made provider-status reconciliation idempotent: successful and failed results are persisted as sanitized response receipts; duplicate requests replay the original result without repeating the provider call, including when the upload lifecycle later changes.
- Reusing a key for a different target returns HTTP 409 and creates a dedicated append-only conflict audit event.
- Extended Audit Explorer's metadata allowlist and added a bounded, `audit.read`-gated operator action history to the Uploads tab.
- Added frontend idempotency-key reuse after ambiguous network errors and a fresh key after definitive HTTP responses.
- Backend, frontend, migration and dependency-boundary CI must be verified against the final implementation commits before this slice is marked complete.


## Nexora Office — Operator Action Receipt Retention (2026-12-09)

- Added `cleanup_operator_action_receipts` to prune completed Control Plane idempotency receipts only; in-progress receipts are excluded.
- Default replay-receipt retention is 90 days via `CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS`; command supports dry-run and bounded batches (default 1,000; maximum 10,000).
- Cleanup does not touch append-only `ControlPlaneAuditEvent` rows. The separate audit retention setting remains defaulted to indefinite retention.
- Added management-command tests for dry-run, completed-only deletion, audit preservation and invalid configuration.
- The command is available for deployment scheduling, but no production scheduler cadence is configured or claimed in the repository.
- CI verification is pending for the new commit.


## Nexora Office — Operator Action Anomaly Monitoring (2026-12-09)

- Added read-only `operator_action_monitoring.py` aggregation over existing append-only Control Plane audit events and idempotency receipts.
- Initial rolling thresholds: 3+ idempotency conflicts in 24 hours, 3+ failed operator provider reconciliations in one hour, and 10+ actions by one operator in one hour.
- Integrated aggregate signals into the Uploads API and Expo Uploads screen. The monitoring summary and action history are returned only to principals with `audit.read`; other service readers receive no anomaly summary.
- Added migration `0012_operator_action_actor_created_index` to support actor/time-window aggregation.
- API output contains aggregate counts only; operator identifiers, emails, idempotency hashes, fingerprints, credentials and raw provider errors are excluded.
- Alerts are operational heuristics, not fraud or compromise findings. Detection does not block operators, alter upload lifecycle, or retry transfer data.
- Added tests for threshold detection, time-window boundaries, identity redaction and RBAC gating. CI verification is pending.


### Operator Action Anomaly Monitoring verification

- Backend CI run `48309277947` passed on commit `9242418b280b4c10e9f2ef413eff0722260645dc`: Django checks, migration application, Ruff and 219 tests passed (including the new anomaly-monitoring tests).
- Nexora API Guardrails run `48309277921` passed: 65 Control Plane and anomaly-monitoring tests passed; feature-domain regression suite passed with 232 tests.
- Frontend CI run `48308484970` passed on the Nexora Office UI commit `8e78fc031b49e525140c901d9ccaced3f68964f2`; Nexora Office mobile typecheck passed.
- Dependency Boundaries run `48309277972` passed for both isolated frontend and backend environments.
- The repository-wide migration drift check remains scoped to its established clean domains; Control Plane has pre-existing autogenerated index-name drift. The new `0012` migration is applied successfully by Backend CI, and its model state is covered by the migration's explicit schema change.


## Nexora Office — Security Incident Triage & Operator Response (2026-12-09)

- Added a persistent Control Plane security-incident case model linked to active operator anomaly signals. Cases are deduplicated by alert type and UTC time bucket; repeated API requests do not create duplicate cases.
- Added permission-gated mobile APIs: case/signal listing for security readers, auditors and operations managers; case creation and state/assignment/note updates require `operations.manage`.
- Supported workflow: open → acknowledged → investigating → resolved or false-positive. Closed cases are terminal; closure requires a reason code. Assignment is restricted to enabled Control Center operators.
- Every case creation and update writes a separate immutable Control Plane audit event. Case notes are bounded; raw provider credentials and anomaly identities are not added to the signal summary.
- Added Nexora Office Expo Router Incidents tab and typed API client. Operators can create a case from an active anomaly and move it through permitted states.
- No automatic account blocking, upload mutation, transfer retry, or automated incident closure is performed.
- Backend and frontend CI results must be checked against the final commit before this stage is considered verified.


### Security Incident Triage verification

- Final backend implementation commit: `f4af9ade5dca3c4ae2a2062fb925216befbf815c`.
- Backend CI run `48312386062` passed: Django checks, clean-domain migration drift check, migrations applied, Ruff passed and 221 tests passed.
- Nexora API Guardrails run `48312386041` passed: Control Plane suite 101 passed; feature-domain regression suite 234 passed.
- Dependency Boundaries run `48312385932` passed for both isolated backend and frontend environments.
- Frontend CI run `48311712266` passed, including Nexora Office mobile typecheck. This run covered the frontend files introduced in the initial implementation commit; subsequent commits changed backend/tests only.
- Earlier intermediate CI failures were corrected: incident routes had escaped newline characters, the triage test was importing the anomaly collector locally instead of using the shared injectable collector, and the audit event contract test was updated for the two new event types.
- All implementation and corrective commits are on `main`. No production runtime deployment or live operator exercise is claimed by CI.


- Follow-up frontend refinement commit `c2cf69ca02fe0223ead6c2db7e73f721196dd433` added the investigation-note editor to the Incidents screen.
- Frontend CI run `48312748581` passed on that commit; Nexora Office mobile TypeScript check passed.
- Dependency Boundaries run `48312748601` passed for both isolated backend and frontend environments.
- Incident assignment and note updates are supported by the backend API; the mobile UI currently exposes note entry and state transitions, while assignment selection remains a follow-up UI task.


## Nexora Office — Security Incident Escalation & Notification Workflow (2026-12-09)

- Extended Control Plane security incidents with acknowledgement/resolution deadlines, escalation level and last escalation timestamp.
- Added initial severity SLAs: critical 15-minute acknowledgement / 60-minute resolution; warning 60/240 minutes; informational 240/1,440 minutes. These are initial operational defaults and should be calibrated against deployment policy.
- Added `process_due_security_incident_escalations` and the bounded `escalate_security_incidents` management command (default 100, maximum 1,000). It advances active incidents to level 1 for missed acknowledgement and level 2 for missed resolution.
- Added recipient-scoped in-app notifications with a unique constraint per incident, recipient and escalation level. Delivery targets the assigned operator only when they have security/operations management permission; otherwise active authorized security/operations operators are notified.
- Added notification inbox data to the Incidents API and a permission-gated mark-as-read endpoint. Read acknowledgements and escalation transitions are recorded in immutable Control Plane audit events.
- Updated the Expo Incidents screen with SLA deadlines, escalation level, unread notification count and notification acknowledgement.
- Registered the command in worker heartbeat and scheduler reliability monitoring. Configure `NEXORA_SCHEDULE_INCIDENT_ESCALATION_SECONDS` to the real deployment cadence. The repository does not provision a production scheduler.
- Notifications are in-app only. Email, SMS and Expo push delivery are not implemented in this stage.
- Backend CI run `48314843236` passed on commit `cef4343ff70231fbe356d3ddabc857ee9cd8b896`: Django checks, migration application, Ruff and 223 tests passed.
- Nexora API Guardrails run `48314843169` passed: Control Plane + escalation suite 103 passed; feature regression suite 236 passed.
- Frontend CI run `48314866410` passed on commit `0fcaa9cf100ad420cec7e3a3fac6014ddfd0ebf3`, including Nexora Office mobile typecheck.
- Dependency Boundaries run `48314960805` passed on workflow commit `5f45d8e7ffc7cfd3dd7c2c8c843c017d587fb1f9`.
- Verification confirms CI behavior only; no production scheduler cadence, external push provider or live deployment has been configured or exercised.


- Final SLA-creation assertion and audit-summary verification are included in commit `567ce778cee04f76a44e471e378f40e48cd008ec`.
- Final Backend CI run `48315763602` passed: Django checks, migration application, Ruff and 223 tests.
- Final Nexora API Guardrails run `48315763500` passed: 103 Control Plane tests and 236 feature regression tests.
- Final Dependency Boundaries run `48315763407` passed for isolated backend and frontend environments.
- Frontend CI run `48314866410` passed on the frontend implementation and documentation commit, including the Nexora Office mobile typecheck.


## Nexora Office — Incident FCM Delivery Outbox (2026-12-09)

- Added `ControlPlaneIncidentPushDelivery`: one durable receipt per incident notification and Android device, with unique notification/device constraint, status, attempt count, next-attempt time, sent time, provider message ID, and sanitized error code. Plaintext push tokens are never stored in the outbox.
- Added `incident_push_delivery.py` and the bounded `deliver_incident_notifications --limit 100` command. The worker decrypts the token only immediately before send, calls the existing Firebase Messaging adapter, retries transient failures with exponential backoff (maximum five attempts), and disables FCM tokens reported as unregistered or sender-mismatched.
- Added a dedicated worker heartbeat and `NEXORA_SCHEDULE_INCIDENT_PUSH_DELIVERY_SECONDS` schedule monitoring. A blank interval remains unconfigured; deployment must create the real scheduler.
- Authorized incident inbox responses now include aggregate delivery status and counts without token/device identifiers. Nexora Office Incidents UI displays the aggregate state.
- Delivery semantics are at-least-once across a process crash after Firebase acceptance but before receipt completion; a duplicate push is possible in that narrow window. In-app notifications remain independent.
- Android FCM only. iOS/APNs, physical-device end-to-end verification, and production scheduler provisioning remain pending. No claim of live delivery until credentials and native build are configured.
