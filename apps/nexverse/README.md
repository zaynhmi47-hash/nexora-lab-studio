# Nexverse

Nexverse is the reading, publishing and entertainment product in the Nexora ecosystem. The product is one modular application: reading and discovery first, followed by creator publishing, publisher operations, monetization and broader media formats.

## Mobile app

The Expo Router application is in `mobile/`.

```bash
pnpm install
pnpm --filter nexverse-mobile start
pnpm --filter nexverse-mobile typecheck
```

Current mobile surfaces include Home, Discover, Library, Profile, story detail, reader, Creator Studio and the internal Publisher Studio. Home and Discover load the public catalog from Nexora API; work detail loads published chapter metadata; the reader requests chapter content from the API and displays server-denied premium access without exposing paid bodies. Library reads authenticated reading progress and supports resume; reader preferences are stored locally.

## Backend boundaries

- Nexverse domain APIs live in `services/nexora-api/apps/nexverse/` and are mounted under `/api/v1/nexverse/`.
- Identity is anchored to the shared Nexora Core `NexoraUser`; Nexverse does not create a second account system.
- Creator endpoints provide author onboarding, draft works and chapters, ownership-scoped editing and submission for review.
- Moderation endpoints provide a protected queue, manuscript review, approve/reject decisions and an audit history.
- Only works with both published publication status and approved review status appear in public catalog and chapter delivery APIs.
- Paid chapter bodies remain withheld with `ENTITLEMENT_REQUIRED` until a verified payment has created an active server-side entitlement. Never implement paid-content authorization only in the mobile client.
- Reuse Nexora Core identity, files, notifications and generic payment primitives.

## Public catalog and reader API

- `GET /api/v1/nexverse/works/` supports `q`, `genre`, `language`, `page` and `page_size` filters.
- `GET /api/v1/nexverse/works/{work_slug}/` returns public work metadata and published chapter metadata.
- `GET /api/v1/nexverse/works/{work_slug}/chapters/{chapter_id}/` returns free-preview content or paid content for a user with an active entitlement; otherwise paid chapters respond with `ENTITLEMENT_REQUIRED` and HTTP 403.

The mobile catalog client maps the API DTOs into display models and does not fall back to sample stories when the server is unavailable. Configure `EXPO_PUBLIC_NEXORA_API_URL` in `mobile/.env.example` for the public reader as well as Publisher Studio.

## Publisher Studio API

- `GET /api/v1/nexverse/moderation/queue/`
- `GET /api/v1/nexverse/moderation/works/{work_id}/` (includes safe PDF/EPUB source metadata)
- `GET /api/v1/nexverse/moderation/works/{work_id}/document-preview/` (active moderator only; five-minute signed preview of a clean submitted source)
- `POST /api/v1/nexverse/moderation/works/{work_id}/decision/` with `{"decision":"approve","note":"...","publishDocument":true|false}` or `{"decision":"reject","note":"..."}`

The backend verifies Firebase ID tokens through `FirebaseIdentityAuthentication` and enforces the active Nexverse moderator role on every request. Roles are provisioned operationally for existing Nexora identities: `reviewer` can inspect/reject, `publisher` can approve/publish, and `admin` can do both. The publisher must explicitly inspect the clean source document and set `publishDocument=true` to bind it to the approved publication; otherwise only chapter text is published and the source file remains private. Decisions are persisted with a review audit event. The mobile client does not grant moderator permissions.

## Firebase Auth bridge

The mobile app registers `getNexoraCoreAccessToken` as the moderation API token provider during root-layout startup. It uses Firebase Auth with React Native AsyncStorage persistence and calls `currentUser.getIdToken()` on demand; ID tokens are not copied into app storage or hardcoded. If Nexora Core has already initialized the default Firebase Auth instance in the same runtime, the adapter reuses it.

Publisher Studio now has an email/password sign-in screen for pre-provisioned moderator accounts. It does not offer public account registration. Configure Email/Password in Firebase Authentication only if this sign-in method is intended for moderator accounts. The same Firebase project and Nexora identity mapping must be used by the backend.

Configure the variables in `mobile/.env.example`: `EXPO_PUBLIC_NEXORA_API_URL` (API origin without `/api/v1`) and the `EXPO_PUBLIC_FIREBASE_*` client configuration. If the app must initialize Firebase itself, the minimum required Firebase values are API key, project ID and app ID; other Firebase client fields are optional for this Auth flow. If Nexora Core has already initialized the default Firebase app in the same runtime, the bridge reuses that app and does not require a second Firebase configuration.

This adapter uses the Firebase identity provider; it does not claim that a reusable cross-app Nexora Core auth package or full SSO lifecycle is complete. The server remains authoritative for identity mapping and moderator permissions.

Never place Firebase Admin service-account credentials in Expo environment variables. Client Firebase configuration values are public identifiers; server credentials belong only in the backend secret environment.

## Moderator provisioning

An operations administrator provisions a moderator against an existing Nexora identity from the Django shell:

```python
from apps.identity.models import NexoraUser
from apps.nexverse.models import NexverseModerator

user = NexoraUser.objects.get(email="moderator@example.com")
NexverseModerator.objects.update_or_create(
    user=user,
    defaults={"role": NexverseModerator.Role.ADMIN, "is_active": True},
)
```

## Validation notes

Run the commands above after installing workspace dependencies. A successful GitHub write is not evidence that the app type-checks or that a live Firebase/API environment is configured; those checks must be run in the repository environment with the required environment variables.


### Nexverse identity session

- Publisher Studio login uses the Nexora Firebase Authentication project with Email/Password.
- Firebase Auth persistence uses React Native AsyncStorage. The signed-in user session is observed in the Profile tab and can be signed out there.
- The mobile client requests a fresh Firebase ID token for every moderation API request; the API verifies the token and resolves the internal Nexora identity.
- Enable Email/Password in Firebase Authentication and configure the public Expo Firebase client values from `.env.example`. Never put Firebase service-account JSON or private server credentials in the mobile app.
- Provision a moderator separately through the Django admin/shell. A Firebase login alone does not grant moderation privileges.


## Reader progress, purchases and entitlements

- `GET /api/v1/nexverse/reader/progress/` and `GET|PUT /api/v1/nexverse/reader/progress/{work_id}/` store per-account reading progress for eligible free-preview chapters.
- `GET /api/v1/nexverse/reader/bookmarks/` and `POST|DELETE /api/v1/nexverse/reader/bookmarks/{work_id}/` manage private library bookmarks.
- `GET /api/v1/nexverse/reader/offers/?workId={work_id}` returns active server-managed chapter prices.
- `POST|GET /api/v1/nexverse/reader/purchases/` creates idempotent purchase intents and lists the current account's purchase history. The client supplies a chapter ID and idempotency key only; price and currency are snapshotted from the server.
- `GET /api/v1/nexverse/reader/entitlements/` lists active paid access rights for the current account.

A purchase intent starts as `pending` and does not grant access. `confirm_verified_purchase` is an internal service contract; only a future trusted payment adapter may call it after validating provider webhook authenticity and transaction details. No public payment-settlement endpoint or gateway integration is enabled.

## Creator earnings ledger

- `GET /api/v1/nexverse/creator/earnings/` returns the authenticated creator's own purchase-attribution ledger.
- Verified paid purchases create a credit entry; refunds append a reversal entry instead of rewriting the original credit.
- The ledger currently reports gross sales attribution before platform fees, tax, withholding, payout reserves or other commercial policy. It is not a withdrawable balance and does not trigger payouts.
- Payment provider verification, creator revenue-share policy, tax treatment, payout onboarding and actual transfers require separate implementation and operational approval.


## Creator chapter pricing

- `GET /api/v1/nexverse/creator/works/{work_id}/chapters/{chapter_id}/price/` reads the authenticated author's price configuration.
- `PUT` on the same endpoint sets or updates `amountMinor` and a three-letter currency code. The server validates the amount and ownership; client-supplied prices are never used to create a reader purchase.
- `DELETE` deactivates the current price so it no longer appears in public offers. Existing purchase records retain their amount and currency snapshots.
- Free-preview chapters cannot be priced. A creator cannot inspect or modify another author's chapter price.
- The current price model is a single active configuration per chapter. Full price-version history and creator revenue-share policy remain separate follow-up work.


---

# Nexverse Engineering Progress Report

**Last audited:** 29 November 2026  
**Repository:** `zaynhmi47-hash/nexora-lab-studio`  
**Branch:** `main`  
**Latest inspected Nexverse commit:** `25a915c29c232057e176ff7e15145ca04fac748d`

> Progress percentages are engineering estimates against the full Nexverse product scope, not commit counts. Code/documentation presence alone does not establish production readiness.

## Overall status

**Estimated product implementation: 34%**

| Workstream | Estimated completion | Audit status |
|---|---:|---|
| Backend domain, catalog and reader APIs | 60% | Core API surfaces present; runtime verification required |
| Backend creator, upload and moderation | 48% | Draft workflow, upload pipeline, import and review APIs present; production gaps remain |
| Backend monetization and creator earnings | 35% | Offers, purchase intents, entitlements and gross attribution ledger exist; settlement/payouts absent |
| Mobile reader and discovery UI | 45% | Home, Discover, Library, Profile, work detail and reader documented as API-connected |
| Mobile creator and publisher UI | 40% | Creator/Publisher Studio, upload/review and chapter editing flows documented |
| Firebase and platform integration | 30% | Auth/Storage adapters and configuration path documented; live deployment unverified |
| Quality, security and release readiness | 15% | Focused tests exist in source; full test/typecheck/CI/security/device validation unconfirmed |

The product scope includes books, PDFs, articles, video, music, creator/publisher operations, rights management, subscriptions, advertising, analytics and international-scale delivery. Several domains are not yet implemented; the overall estimate is therefore conservative.

## Completed or present in the repository

### Backend
- Nexverse API routes are mounted under `/api/v1/nexverse/`.
- Public catalog supports search and filters; work detail exposes chapter metadata.
- Reader delivery distinguishes free previews from paid chapters and checks access server-side.
- Creator profile/work/chapter APIs include ownership-scoped editing and submission.
- Moderation queue, work review and approve/reject decisions use role checks and audit history.
- Firebase identity authentication protects creator/moderator APIs and resolves the shared Nexora identity.
- Upload sessions validate ownership, MIME/extension, size and expiry; completion checks uploaded object metadata.
- Asset processing validates file signatures and bounded file structures, extracts basic metadata and reports retryable failures.
- EPUB/TXT manuscript extraction proposes chapter sections; creator confirmation imports draft chapters transactionally and prevents duplicate imports.
- Chapter ordering validates the complete unique chapter list and uses a database transaction with row locks.
- Reader progress, bookmarks, offers, purchase intents, entitlements, creator earnings attribution and chapter price configuration have API surfaces.

### Frontend
- Expo Router mobile app exists at `apps/nexverse/mobile`.
- Home, Discover, Library, Profile, work detail and reader surfaces are documented.
- Firebase Auth bridge uses the default Firebase app when available, AsyncStorage persistence and fresh ID tokens for protected API requests.
- Publisher Studio has sign-in for pre-provisioned moderator accounts; it does not provide public moderator registration.
- Creator upload center and manuscript review/import flows are documented.
- Creator Chapter Studio supports draft chapter editing, local preview and explicit save through the owner-scoped API.
- Mobile API clients for chapter editing and ordering have been added.

## Remaining work

### P0 — verify and stabilize current implementation
- Run the complete Nexverse Django test suite and migrations in the actual Codespace.
- Run mobile TypeScript typecheck, Expo dependency diagnostics and Android launch/build.
- Verify API/mobile contract parity, error states, pagination, empty states and session expiry.
- Verify Firebase Auth and Storage against the intended project, storage rules and deployment configuration.
- Add or confirm CI jobs for backend tests, mobile typecheck and workspace boundary checks.
- Perform security review of upload paths, private object access, moderator roles, paid chapter delivery and identity mapping.

### P1 — complete the core publishing lifecycle
- Finish upload retry/resume UX, progress, cancellation and failure recovery.
- Operationalize the asynchronous processing worker with a production scheduler/process manager; add monitoring and alerting for queued, stale, and exhausted jobs.
- Validate and deploy the bounded scanned-PDF OCR pipeline with real worker images and representative scan fixtures.
- Add secure private preview/delivery and operationally validate the ClamAV upload gate; structural validation remains separate from malware detection.
- Implement revision/version history, autosave and conflict handling for creator editing.
- Complete publication scheduling, correction, archive and takedown workflows.
- Add cover/asset management and rights/licensing metadata with auditable ownership claims.

### P1 — monetization completion
- Integrate a trusted payment provider and verified, idempotent webhooks.
- Implement purchase settlement; purchase intent alone must never grant paid access.
- Define refunds, entitlement expiry/revocation and subscription lifecycle.
- Define creator revenue share, platform fees, taxes, payout onboarding and payout reconciliation.
- Integrate financial audit/reporting through Nexora Finance rather than duplicating accounting.

### P2 — broaden the media product
- Video/audio upload, transcoding, streaming/playback and delivery controls.
- Follow/following, creator channels, notifications and audience engagement.
- Search ranking, recommendations, reading/watch/listening history and analytics.
- Advertising, premium plans and subscription entitlements.
- Rights reporting, copyright complaints, moderation escalation and transparency tools.
- Accessibility, localization, offline/download policy and responsive web experience.

## Parallel delivery model

Backend and mobile work must advance in the same milestone. Each feature defines its API contract, backend behavior/tests and frontend screen/client/state/error handling together. Mock/contract fixtures are temporary integration support only; failed API requests must not silently fall back to sample data.

| Parallel lane | Next deliverables |
|---|---|
| Backend | Run tests/migrations; close upload/publication gaps; worker-based processing; payment webhook contract |
| Frontend | Validate Expo/typecheck; finish upload progress/retry and chapter workflow states; connect purchase/entitlement UI |
| Integration | Contract tests, Firebase environment verification, creator-to-reader end-to-end scenario |
| Quality | CI, security checks, Android device testing and release checklist |

## Verification record

- Repository files and recent commits were inspected on `main`.
- Source includes focused API tests for public catalog/reader access and upload-session/asset-processing cases.
- Tests being present in the repository is **not** proof that they pass.
- No live command execution, complete backend test run, Expo typecheck, Android build, Firebase deployment or end-to-end test was performed during this audit. These results remain **unverified**, not passed.
- Configuration instructions identify Firebase project `nexora-73cfa`; actual credentials, bucket, rules and deployed state were not verified.

## Progress update rule

Update this report in the same milestone whenever backend or frontend work is merged into `main`. Record commit, changed capability, test command and actual result, remaining blockers, and revised percentage. Do not increase the percentage solely because documentation or scaffolding was added.


---

# Engineering Update — Upload processing concurrency

**Date:** 28 November 2026  
**Branch:** `main`

### Backend
- Replaced the read-then-save processing transition with a conditional database update.
- Only `uploaded` and retryable `failed` sessions can be atomically claimed.
- A competing or stale request receives HTTP 409 with `ASSET_PROCESSING_CONFLICT`.
- Added a focused API regression test asserting that an already-processing session is not processed again.

### Frontend
- When Firebase transfer fails after the backend has created an upload session, Upload Center now refreshes the asset library.
- This exposes the server-side session state instead of leaving the UI unaware of a partially completed attempt.

### Verification
- Source-level changes committed; automated Django tests, mobile typecheck and Android build have **not** been executed in the Codespace during this turn.
- The new regression test covers the already-processing state. A database-backed concurrency stress test remains outstanding.

### Progress
- Overall product estimate remains **34%** pending executable test results.
- Backend creator/upload/moderation workstream: estimate remains **48%** until test execution and broader upload lifecycle validation.
- Mobile creator/publisher workstream: estimate remains **40%** until typecheck and device validation.


## Engineering Update — Upload cancellation lifecycle

**Date:** 28 November 2026  
**Branch:** `main`

### Backend
- Added authenticated `POST /api/v1/nexverse/creator/uploads/{session_id}/cancel/`.
- The endpoint is owner/work scoped and atomically transitions only `created` sessions to `expired`; it is idempotent for an already expired session and rejects uploaded/processing/ready assets.
- No storage object deletion is attempted in this request path. Orphan-object cleanup requires a separate retention worker and is not claimed as implemented.

### Mobile
- Upload Center exposes a cancel action while Firebase resumable upload is active.
- Cancelling stops the Firebase upload task, then closes the backend session and refreshes the asset library.
- Existing progress display and completion flow remain in place.

### Verification
- GitHub source files were re-fetched after writes and the new endpoint, route, service call and UI callback were confirmed present.
- Django tests, mobile TypeScript typecheck, Expo diagnostics and Android build were **not executed** in this environment. Runtime correctness remains unverified.
- A transfer cancelled after an object has already completed but before completion API acknowledgement may race with the backend; the server deliberately refuses to cancel non-created sessions rather than silently changing a verified asset.

### Progress
- Overall estimate remains **34%**. No percentage increase is recorded until the backend and mobile checks run in the repository environment.


## Engineering Update — Upload recovery and Storage cleanup

**Date:** 29 November 2026  
**Branch:** `main`

### Backend
- Added the `cleanup_nexverse_uploads` Django management command.
- The command expires stale `created` sessions, applies a grace period, then checks and deletes their private Firebase Storage object. It targets only `expired` sessions, leaves audit records intact, logs failed deletes for retry, and supports `--dry-run`, `--limit`, and `--grace-hours`.
- Added a Django API test covering cleanup of an expired object without deleting an uploaded/verified session.

### Mobile
- Local-file read failures and size mismatches now attempt to close the newly created session.
- Firebase transfer failures also attempt to close the unfinished session; when the API is unreachable, the 20-minute expiry and cleanup command provide the fallback.

### Operations and limitations
- Preview: `cd services/nexora-api && python manage.py cleanup_nexverse_uploads --dry-run`.
- Execute: `python manage.py cleanup_nexverse_uploads`.
- A production scheduler still needs to invoke the command periodically. This commit does not configure cron/Celery or implement persistent byte-offset resume across app restarts.
- The command does not delete records, and it never targets verified or processing assets.

### Verification
- GitHub source files were re-fetched after changes. Automated Django tests, mobile typecheck, Expo diagnostics and Android build were not run in this environment; runtime behavior remains unverified.
- Overall progress estimate remains **34%** pending executable verification and end-to-end validation.

## Engineering Update — Asynchronous asset processing queue

**Date:** 29 November 2026  
**Branch:** `main`

### Backend
- Added the durable one-to-one `NexverseAssetProcessingJob` model and migration `0011_nexverse_asset_processing_jobs`. Existing upload sessions already in `processing` are backfilled into the queue.
- The creator process endpoint now atomically transitions eligible sessions to `processing`, creates/resets one job and returns HTTP 202. Repeated requests while processing return the current state; they do not create another job.
- Added `process_pending_nexverse_asset_jobs()` and `python manage.py run_nexverse_asset_worker`. The worker has bounded batches, a 15-minute lease, stale-job recovery, exponential retry backoff and a five-attempt default. Structural validation failures are terminal; transient storage failures retry; exhausted jobs move the upload session to `failed`.
- No Celery/Redis dependency was added. The queue uses database row locking; multiple worker processes require a database with row-lock support (for example PostgreSQL). SQLite development should run one worker process.

### Mobile
- Upload Center now treats HTTP 202 as queued work rather than claiming the asset has passed inspection.
- While any asset is processing, the screen silently refreshes the owner-scoped upload library every 2.5 seconds and updates to the final status without the full-screen loading flicker.
- Existing upload, cancellation, manuscript import and retry controls remain in place.

### Operations
- Run a worker batch from `services/nexora-api`: `python manage.py run_nexverse_asset_worker --limit 20`.
- Production must supervise or schedule the worker. The code adds the worker command but does not configure a deployment scheduler or process manager.
- The asset worker requires a ClamAV clean verdict before structural validation can mark an upload ready. OCR runs in the separate manuscript-extraction worker; transcoding, publication approval and reader delivery remain separate.

### Verification
- Added/updated Django tests for queued job creation, worker success, invalid file rejection, transient storage retry, and owner isolation.
- Source files and commits were written to `main`; Django tests, migration execution, mobile typecheck, Expo diagnostics and Android build have **not** been run in the Codespace during this turn. Runtime behavior remains unverified.
- Overall product estimate remains **34%**. No percentage increase is recorded until the worker, migrations and mobile polling are executed and validated.


## Engineering Update — Upload worker visibility and safe telemetry

**Date:** 29 November 2026  
**Branch:** `main`

### Backend
- Extended the owner-scoped upload library response with a compact `processingJob` object: queue status, attempt count, next eligible time, lease time and completion time.
- Upload sessions are fetched with `select_related("processing_job")` to avoid a per-item database query when listing the creator's assets.
- Raw worker exception text and internal storage details are deliberately excluded from the API payload.

### Mobile
- Extended the upload API type contract with the processing-job state.
- Upload Center now distinguishes a queued job from active worker execution and shows the attempt count while processing. Existing polling and retry behavior are retained.

### Verification
- Added a backend regression test for the owner upload library's job-state payload and its omission of raw internal errors.
- GitHub source writes completed on `main`. Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build were **not executed** in this environment. Runtime behavior remains unverified.
- CI status has not yet been checked for this milestone.

### Progress
- Overall product estimate remains **34%**; no increase is recorded until executable verification and end-to-end validation are completed.


## Engineering Update — Fenced worker claims

**Date:** 29 November 2026  
**Branch:** `main`

### Backend
- Added nullable UUID `claim_token` to `NexverseAssetProcessingJob` with migration `0012_nexverse_processing_job_claim_token`.
- Each worker claim receives a fresh token. Success, validation rejection and transient retry/failure updates now require the job to remain in `processing` with the same token.
- Job and upload-session finalization are performed in one database transaction. If a lease expires and another worker claims the job, the older worker cannot overwrite the newer claim's result.
- The token is internal and is not exposed by the creator upload API.

### Regression coverage
- Added a test that simulates a replacement claim during storage download and verifies that the stale worker cannot mark the session ready or alter the replacement claim.

### Important boundary
- Fencing prevents stale workers from committing stale state. It does not stop duplicate computation if a prior worker remains stuck after its lease expires. Processing calls still need bounded execution and a lease longer than expected processing time.

### Verification
- Migration, Django test suite, mobile typecheck, Expo diagnostics and Android build were not executed in this environment. Runtime and database-lock behavior remain unverified.
- Overall progress remains **34%** until executable verification and end-to-end checks are completed.


## Engineering Update — Processing worker lease heartbeat

**Date:** 29 November 2026  
**Branch:** `main`

### Backend
- Added a periodic lease heartbeat during Storage download and asset inspection. It refreshes `locked_at` while the worker is alive, so a valid long-running job is less likely to be reclaimed merely because its initial lease elapsed.
- Heartbeat updates are fenced by the current claim UUID and processing status. A replaced/stale worker cannot refresh another worker's lease; existing fenced finalization remains the final protection against stale writes.
- Heartbeat uses its own Django connection lifecycle, a bounded interval (maximum 60 seconds; no more than one third of the configured lease), and is stopped/joined after each job attempt.

### Mobile
- Upload Center now displays the last worker lease refresh time for assets in active processing, using the existing owner-scoped `lockedAt` field.

### Regression coverage and verification
- Added a focused test proving a current claim can refresh its lease and a stale token cannot.
- Source changes were committed directly to `main`. Django tests, threaded behavior against PostgreSQL, mobile typecheck, Expo diagnostics and Android build were not executed in this environment.
- A heartbeat improves recovery semantics but does not replace worker process supervision, database monitoring or execution timeouts. If a worker is blocked indefinitely, operational timeouts and process supervision are still required.

### Progress
- Overall Nexverse estimate remains **34%**. No increase is recorded before executable verification and end-to-end validation.


### Additional audit correction
- During post-change review, the worker completion counter was found to increment even when claim-token fencing correctly rejected a stale worker's finalization. The counter now increments only when the current claim actually commits the completed state. This keeps the management command's reported completion count aligned with durable database state.


## Engineering Update — Queue observability

**Date:** 29 November 2026  
**Branch:** `main`

### Backend operations
- Added read-only management command `inspect_nexverse_asset_queue`.
- Reports queued, ready-to-run, delayed retry, processing, stale processing, failed and completed counts, plus oldest queued/lease timestamps.
- Supports configurable `--stale-after-minutes` (default 15) and machine-readable `--json` output.
- The report excludes raw exception messages, claim tokens, storage paths, filenames and user identifiers. It does not mutate or retry jobs.

### Regression coverage
- Added tests for queue state counts, stale-lease detection, omission of sensitive worker error details and invalid stale thresholds.

### Operations
Run from `services/nexora-api`:
```bash
python manage.py inspect_nexverse_asset_queue
python manage.py inspect_nexverse_asset_queue --stale-after-minutes 20 --json
```
Use this output in scheduled monitoring. Tune the stale threshold consistently with worker lease and heartbeat settings; investigate a stale count before manually retrying jobs.

### Verification
- Changes are committed directly to `main`.
- Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build have not been executed in this environment. Queue metrics are therefore implemented but not yet runtime-verified.
- Overall Nexverse estimate remains **34%** pending executable and end-to-end verification.


## Engineering Update — PDF manuscript processing

**Date:** 29 November 2026  
**Branch:** main

### Backend
- Added pypdf>=5.0,<7.0 to backend requirements.
- Background asset inspection now parses PDF structure, rejects unreadable/encrypted documents, records the page count and title, and enforces a 500-page maximum.
- The creator manuscript extraction endpoint now supports PDF text extraction page-by-page with a 20-million-character cap. Extracted text is passed through the existing chapter-heading proposal logic; encrypted, corrupt, oversized and text-empty PDFs do not create chapters automatically.
- The existing owner-scoped chapter import endpoint remains the only persistence path. It creates draft chapters only after explicit creator confirmation.

### Mobile
- Manuscript extraction types now include PDF.
- Upload Center displays the PDF page count and exposes the existing review/import action for ready PDF manuscripts. The review screen continues to support editing, reordering and removing proposals before saving drafts.

### Boundaries
- Scanned-page OCR is now integrated into manuscript extraction. It depends on Tesseract and language data being installed on every extraction worker; OCR results still require creator review.
- The 50 MiB upload cap remains in force. PDF parsing is capped at 500 pages and extracted text at 20 million characters.
- No PDF content is auto-imported or published. ClamAV scanning is required before manuscript extraction; structural parsing is not a malware scanner.

### Verification
- Backend and mobile source changes were committed directly to main.
- Django tests, migration checks, mobile TypeScript typecheck, Expo diagnostics and Android build were not executed in this environment. Runtime behavior remains unverified.
- Overall Nexverse progress remains 34% pending executable verification and end-to-end validation.


## Engineering Update — Durable manuscript extraction jobs

**Date:** 29 November 2026  
**Branch:** main

### Backend
- Added `NexverseManuscriptExtractionJob` with a one-to-one relation to the ready upload session, queued/processing/completed/failed states, attempt count, lease, claim token, retry time and private result object reference. Migration: `0013_nexverse_manuscript_extraction_jobs`.
- The creator extraction API now starts an idempotent job with HTTP 202. GET returns queue status, a generic terminal failure, or the completed proposal payload.
- Added a dedicated extraction worker command. It runs PDF/EPUB/TXT parsing outside the API request, uses claim fencing, heartbeat and stale recovery, retries transient failures with bounded backoff, and stores results in private Firebase Storage.
- The database stores only the private result key and byte count, not extracted manuscript contents. Result payloads are capped at 8 MiB and verified before delivery.
- Queue inspection now includes extraction job counts.

### Mobile
- Manuscript review starts the durable extraction job and polls with bounded backoff. The existing edit/reorder/remove/save-as-draft screen is unchanged.
- A polling timeout does not cancel the backend job; the creator can reopen the screen after the worker completes.

### Operations and boundaries
Run the asset validation and manuscript extraction workers as separate supervised processes from `services/nexora-api`:
```bash
python manage.py run_nexverse_asset_worker --limit 20
python manage.py run_nexverse_manuscript_extraction_worker --limit 5
python manage.py inspect_nexverse_asset_queue --json
```
- Production needs separate worker supervision and alerting for both queues.
- Extraction results are private Storage objects. Stale claim output is deleted best-effort; a scheduled orphan-object retention sweep is still required.

- Completed extraction previews carry a SHA-256 digest and a 30-day expiry. The owner API validates size and digest before returning proposals; expired results return HTTP 410 and can be regenerated by starting extraction again.
- Preview and run cleanup with python manage.py cleanup_nexverse_manuscript_results --dry-run and python manage.py cleanup_nexverse_manuscript_results. The command supports --limit and --grace-hours, preserves job audit rows, and only removes expired completed results. Schedule it in production.
- The provider-neutral Storage port has no object-prefix listing operation, so automated orphan-prefix sweeping is not implemented. Claim-specific stale output is still deleted best-effort by the worker.
- Manuscript parsing runs in an isolated Python child process with a hard 90-second timeout. Timed-out children are terminated and handled as retryable worker failures; the parser enforces the 50 MiB input and 8 MiB output limits. This does not yet impose OS-level memory/CPU quotas or provide a malware sandbox.
- OS-level memory/CPU quotas and production scheduler configuration remain outstanding. ClamAV is integrated as a fail-closed upload gate, but the parser timeout is not a sandbox.
- Imported chapters still require explicit creator confirmation and are saved only as drafts.

### Verification
- Source, migration and focused API/worker tests have been committed to main.
- Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build were not executed in this environment. Runtime behavior remains unverified.
- Overall product estimate remains 34% pending executable verification.


## Scanned PDF manuscript OCR

- Manuscript extraction now OCRs PDF pages with sparse native text, while preserving embedded text on ordinary pages. Mixed PDFs are supported.
- OCR is bounded to 50 candidate pages, 144 DPI, 16 million rendered pixels per page, 10 seconds per page and the existing 90-second isolated parser timeout.
- Extraction workers require pypdfium2, pytesseract, the Tesseract executable and configured language data. Default language is `eng+ind`; configure `NEXVERSE_OCR_LANG` to match installed packs. Installing the Python package alone does not install Tesseract.
- OCR proposals remain editable and require explicit creator confirmation before draft import. OCR is not malware scanning, and the process timeout is not an OS-level resource sandbox.
- Backend tests, migration checks, mobile typecheck, Expo diagnostics and Android build have not been executed in this environment. Runtime OCR quality and worker resource usage still require validation on the deployment image.


## Upload malware scanning

- The asset worker now requires a clean ClamAV verdict before it marks any new upload `ready`. The TCP scanner uses bounded `INSTREAM` chunks and fails closed if ClamAV is unavailable or returns an invalid response.
- Configure `NEXVERSE_CLAMAV_HOST`, `NEXVERSE_CLAMAV_PORT` (default 3310) and `NEXVERSE_CLAMAV_TIMEOUT_SECONDS` (default 60) on the worker. ClamAV must run on a private internal network; do not expose its daemon port publicly. Keep virus signatures updated. Verify connectivity with `python manage.py check_nexverse_malware_scanner` from `services/nexora-api`.
- Configure ClamAV stream/file limits above the 50 MiB Nexverse upload cap (for example StreamMaxLength 55M, MaxFileSize 55M, MaxScanSize 100M) and enforce container CPU/memory limits.
- Creator Upload Center shows pending, scanning, clean and infected verdicts. Infected assets are rejected. Scanner outages are retried, never treated as clean. Signature names and raw scanner output are not returned to clients.
- Existing ready uploads are marked legacy-unscanned by migration and must be rescanned from Upload Center before manuscript extraction/import. Both extraction and import APIs require a clean verdict.
- The original object remains in private Storage; this workflow is quarantine-by-access-control, not a separate physical quarantine bucket. ClamAV is one defense layer, not a substitute for structural validation, moderation or authorization.


## Secure asset delivery and preview

- The upload-session creation response returns `storagePath` only because the mobile client needs it for the direct Firebase upload. The creator upload library, completion response, processing response and preview response do not expose the internal object path.
- `GET /api/v1/nexverse/creator/uploads/{session_id}/preview/` is authenticated and owner-scoped. It issues a five-minute Firebase signed GET URL only when the asset belongs to the requesting creator, is `ready`, and has a `clean` ClamAV verdict.
- The mobile Upload Center exposes inline preview for PDF and image assets through the short-lived URL. EPUB and TXT remain on the manuscript extraction/review flow; they are not advertised as inline previews.
- Missing ownership, deleted assets, legacy-unscanned files, infected files, and assets not yet ready do not receive a URL. Provider failures return a generic unavailable response without leaking Storage paths or provider errors.
- Signed URLs are bearer capabilities until expiry. Do not log or persist them. For highly sensitive content, a future authenticated streaming proxy or CDN tokenized delivery layer may be preferable; this endpoint is currently creator-preview only and does not replace reader publication/entitlement delivery.


## Reader document delivery

- Work detail reports `documentAvailable` only for a manuscript source explicitly bound to an approved publication by the moderation decision. A ready upload by itself is never considered published.
- On approval, the moderation transaction clears previous source markers. It binds the newest ready, malware-clean PDF/EPUB manuscript only when the publisher explicitly enables “Terbitkan file PDF/EPUB untuk pembaca” after inspecting its five-minute moderator preview. Otherwise only chapter text is published. Unscanned, infected, incomplete and subsequently uploaded draft assets remain private. Existing assets default to unpublished after migration and must go through the review workflow to become eligible.
- `GET /api/v1/nexverse/works/{work_slug}/document/` checks public publication state and issues a five-minute Firebase signed URL only when every published chapter is readable by the requesting account. Anonymous readers need every published chapter marked as free preview; signed-in readers need active paid entitlements for all remaining chapters.
- The mobile work detail offers a PDF/EPUB handoff only when the approved source exists. The short-lived URL opens in a compatible external viewer. EPUB-derived chapter content remains available through the in-app text reader after creator review and publication.
- This milestone does not yet embed a native PDF/EPUB rendering engine inside the app. External viewer behavior depends on installed device applications; signed URLs are bearer links until expiry and must not be logged or persisted.

## Reader navigation and document formats

The chapter reader now loads the server-published chapter sequence and provides previous/next navigation plus a direct return to the work's chapter list. Chapter access continues to be checked by the backend for every navigation request; the mobile sequence is not an entitlement source.

Approved PDF/EPUB editions are delivered through short-lived signed URLs after publication and entitlement checks. The current mobile action opens that URL with a compatible external viewer. Embedded native PDF/EPUB rendering, document-specific page-position synchronization, bookmarks inside source documents and offline document access remain separate implementation work; they are not implied by the chapter reader.


## Engineering Update — OCR deployment preflight and creator safety gate

**Date:** 1 December 2026  
**Branch:** `main`

- Added `python manage.py check_nexverse_ocr` with JSON mode. It verifies both Python OCR packages, the Tesseract executable, and every language configured by `NEXVERSE_OCR_LANG` (default `eng+ind`). Missing runtime dependencies or language packs fail the command; raw environment diagnostics are not returned.
- Added focused command tests for a ready worker image, a missing language pack, and an unavailable Tesseract executable.
- Upload Center now offers manuscript extraction only when the asset is `ready` **and** the ClamAV verdict is `clean`. Legacy-unscanned assets show the rescan action without simultaneously presenting an extraction action that the backend must reject.
- This preflight does not replace an end-to-end scanned-PDF fixture run in the production worker image. OCR runtime quality and resource use remain unverified.
- Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build were not executed in this environment. Overall Nexverse estimate remains **34%** pending executable verification.


## Engineering Update — Reader position bookmarks

**Date:** 1 December 2026  
**Branch:** `main`

- Added `NexverseReadingBookmark` and migration `0017_nexverse_reading_bookmarks.py` for multiple private position bookmarks per chapter and account.
- Added authenticated list/create/delete API routes. Create checks published chapter visibility, premium entitlement, non-negative position and chapter-length bounds. Delete is restricted to the owning account.
- Added mobile API client and reader controls to save the current reading point, jump to saved points in the active chapter, and delete saved points.
- Added backend tests for create/list/delete, premium chapter denial, out-of-range offsets and cross-account deletion denial.
- Character offsets are proportional reading positions, not PDF page coordinates. PDF/EPUB viewer page synchronization is still not implemented.
- Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build have not been executed in this environment. Overall Nexverse estimate remains **34%** pending runtime verification.


## Engineering Update — Published document metadata contract

**Date:** 1 December 2026  
**Branch:** `main`

- Published PDF/EPUB access now returns the server-inspected format, sanitized document title, validated PDF page count (when available), and uploaded byte size alongside the five-minute signed URL.
- Page count is accepted only from the backend's asset inspection metadata and only when it is an integer between 1 and 500. EPUB page count is reported as unavailable rather than guessed.
- Mobile validates the returned URL/format before handing off to the installed document viewer and displays the document metadata plus a clear expiry/reopen instruction.
- This is a delivery/metadata foundation, not an embedded reader. Native PDF/EPUB rendering, page-level progress/bookmarks and offline document access remain outstanding.
- Added/updated a focused API regression assertion for PDF metadata. Django tests, migration checks, mobile typecheck, Expo diagnostics and Android build were not executed in this environment. Overall progress remains **34%** pending runtime verification.


## Engineering Update — PDF page progress and bookmarks foundation

**Date:** 1 December 2026  
**Branch:** `main`

- Added `NexverseDocumentReadingProgress` and `NexverseDocumentPageBookmark` with user/document ownership, page-range constraints, unique progress per user/source, and indexed lookups.
- Added authenticated API endpoints for PDF page progress and page bookmarks. The backend derives page count from the scanned/published asset metadata, validates every page, and calculates progress percentage server-side.
- Document page state is only available when the source is published, ready, malware-clean, and the reader can access every published chapter. Bookmark deletion is owner-scoped.
- Added mobile API service contracts for reading progress and page bookmarks. The work detail retrieves and displays the last synchronized PDF page for signed-in readers. It cannot yet control the external viewer or update progress from page-change events; that awaits the embedded renderer.
- EPUB page progress is intentionally not represented as page numbers; it needs EPUB CFI/spine-location semantics once the renderer is selected.
- Added regression tests for page progress, invalid page range, page bookmarks, cross-account deletion and entitlement denial. Tests/migrations/typecheck/native build have not been executed here. Overall estimate remains **34%** pending runtime verification.


### PDF page bookmark controls

The mobile work detail now exposes account-scoped PDF page bookmarks: readers can save a manually entered page number, list saved markers and remove them. The API accepts integer page numbers only and validates the range against inspected server metadata. These markers do not synchronize with the external PDF viewer; page-change events and direct resume navigation remain blocked on selecting and integrating an embedded renderer.


PDF page bookmarks are unique per account/document/page. Re-saving a page is idempotent and can update its optional label. The mobile detail screen supports a short optional label for each saved page.


## PDF reading-state consistency

- The PDF progress endpoint now compares saved progress against the latest server-inspected page count. If the source metadata changes and the saved page is no longer valid (or the stored page-count snapshot differs), the API returns no resumable position and sets `staleProgress: true`; the next valid progress save replaces the stale snapshot.
- PDF page-bookmark listing filters out markers beyond the latest page count. The database rows are retained for audit/recovery rather than silently deleted when document metadata changes.
- New regression tests cover stale progress and out-of-range bookmarks after a page-count change. These tests are source-level additions and have not been executed in this environment.


## Mobile stale PDF progress handling

- The mobile reading service now models the backend `staleProgress` response explicitly. The work detail screen does not present an outdated page as a resume position and instead tells the reader that the previous position is no longer valid after the source page-count metadata changed.
- The embedded PDF viewer remains a separate integration milestone. The current Nexverse mobile package does not declare `react-native-webview`; do not add it without installing the SDK-compatible native dependency and regenerating `pnpm-lock.yaml` in the Codespace. External-link rendering remains in place until that native dependency and build are verified.

## Engineering Update — Creator upload retry and recovery

- The mobile Upload Center now retries transient Firebase transfer failures up to two times after the initial attempt.
- Each retry creates a fresh backend upload session and a fresh Storage object path. A failed partial transfer is not reused; its unfinished session is closed best-effort and otherwise expires through the existing server lifecycle.
- The local file is read once before transfer attempts. Progress resets for each attempt, and the Upload Center displays the retry count while recovery is in progress.
- User cancellation is not retried. The active unfinished session is closed best-effort.
- The completion request is deliberately outside the transfer retry loop. If completion fails after Firebase has stored the object, the client does not upload the binary again; the existing idempotent completion endpoint can be called again.
- This is bounded automatic retry, not durable resume across app restarts. Firebase task state is still in memory; persistent resumable upload checkpoints, background transfer, and explicit recovery of an existing session remain future work.
- CI and device-level transfer tests must verify transient network failure, repeated failure, cancellation during retry, and completion API failure before production rollout.

## Engineering Update — Persistent creator upload recovery

- The mobile client stores a bounded list of unfinished upload session identifiers and safe file metadata in React Native AsyncStorage. Firebase ID tokens and signed Storage URLs are never stored in this recovery record.
- When the creator reopens Upload Center, the app asks the backend completion endpoint to reconcile each still-valid session against the actual Firebase object metadata. If the object finished uploading before the app closed, the backend can finalize it and the client clears the local recovery record.
- If Firebase has no complete object yet, the record remains pending until the session expires; the Upload Center tells the creator that the source file must be selected again. Expired, missing and metadata-rejected sessions are removed from the local recovery queue.
- This is durable session reconciliation, not byte-level resumable upload. Firebase Web SDK task state is process-local; an interrupted partial transfer cannot be continued from its last byte by this implementation. Background transfer and persisted resumable upload URLs remain separate work.
- Recovery records are capped at 30 and scoped to the current work when reconciled. The backend remains authoritative for ownership, session expiry and object verification.
- Validation still required in Codespaces/device: Android restart during transfer, restart after binary completion but before API completion, expired session, unavailable network during reconciliation, and switching between creator works/accounts.

## Engineering Update — Resumable upload protocol contract

- Added `RESUMABLE_UPLOAD_DESIGN.md` to define the backend-owned Cloud Storage resumable-session architecture, API contract, security requirements and release tests.
- The resumable session URI is a bearer capability. It must be encrypted at rest on the backend, redacted from logs, and returned only to the authenticated owner over HTTPS. It must not be stored in AsyncStorage.
- The client must reconcile the committed byte offset with the storage provider after interruption; local progress is display-only and is not a resume checkpoint.
- The existing Firebase JS SDK task cannot be treated as a durable cross-process checkpoint. The custom transport must use the provider's documented resumable protocol through a provider-neutral backend adapter.
- Byte-level resume across app restarts is not implemented in this commit. The design contract deliberately blocks a false production claim until backend endpoints, encryption/key management, provider integration and Android restart tests are complete.


## Engineering Update — Resumable upload security boundary

- Corrected the resumable upload design after reviewing Cloud Storage's documented session URI behavior: the URI is a bearer credential and can outlive Nexverse's 20-minute application session.
- The provider URI will remain encrypted on the backend and will not be returned to the mobile app. All chunk writes and offset checks must pass through authenticated, owner-scoped backend proxy endpoints that revalidate session expiry and cancellation on every request.
- This avoids a copied provider URI bypassing Nexora authorization after app-session expiry. The trade-off is backend bandwidth and proxy request cost, which must be measured before rollout.
- Provider session cancellation is not assumed to revoke the URI. The backend must deny all later proxy requests and clean up incomplete objects; the URI remains server-side and redacted.
- The previous design's direct mobile-to-provider URI flow is superseded. Byte-level resume remains unimplemented; retry and session reconciliation remain the active fallback.


## Engineering Update — Resumable upload encrypted state foundation

- Added backend-only encrypted storage fields for the provider resumable URI, acknowledged offset, session creation time and bounded chunk size to the existing Nexverse upload session model. Migration: `0020_nexverse_resumable_upload_state`.
- Added Fernet encryption/decryption helpers with fail-closed behavior when the encryption key is missing, invalid or the ciphertext is tampered with.
- Provider URIs are restricted to HTTPS and exact configured hosts through `NEXVERSE_RESUMABLE_ALLOWED_HOSTS`; arbitrary hosts, embedded credentials and fragments are rejected to reduce SSRF risk in the future proxy.
- Added `NEXVERSE_RESUMABLE_ENCRYPTION_KEY` as a server-side secret setting and declared `cryptography` explicitly. The key must be injected from the deployment secret manager and must never enter mobile configuration or source control.
- Key rotation/re-encryption is not implemented. Keep the key stable while encrypted sessions may still be active; implement a versioned keyring before rotating it.
- Focused backend tests have been added but have not been executed in this environment. Migration application and Django checks are also pending.
- The new encrypted fields/helper are not yet connected to live upload endpoints. Provider session creation, status/chunk proxying, offset reconciliation, cleanup and mobile transport remain the next implementation stages.


## Engineering Update — Cloud Storage resumable transport foundation

- Added a backend-only Google Cloud Storage transport adapter using the documented `Blob.create_resumable_upload_session` method and a create-only generation precondition (`if_generation_match=0`).
- The adapter encrypts and validates the provider session URI before returning from session creation. Status checks and chunk writes decrypt the URI only inside the backend transport and disable HTTP redirects.
- Added provider offset parsing for Cloud Storage `308` range responses and completed `200/201` responses. Non-final chunks must align to 256 KiB; chunk length and expected offset are validated before any provider request.
- Added focused mocked transport tests for encrypted session creation, create-only precondition, zero/partial/completed offsets, chunk range headers, stale offsets and invalid chunk alignment.
- The adapter is not yet wired into authenticated Nexverse API endpoints. No mobile byte-transfer path is enabled. Backend authorization checks, bounded request-body handling, cancellation/expiry enforcement and end-to-end Firebase bucket verification remain required before use.


## Engineering Update — authenticated resumable API and mobile transfer

- Added authenticated endpoints to initialize a provider session, reconcile provider status, and transfer a bounded binary chunk. Every endpoint checks the Nexora user, work ownership, active session state and the 20-minute application expiry.
- The API never returns the provider URI or its ciphertext. The mobile client receives only session ID, chunk size, expected size, expiry and provider-acknowledged byte offset.
- Chunk requests require a valid `Content-Range`, a matching declared body length and a maximum body size of 5 MiB. The backend checks provider status before each write and persists only the offset acknowledged by Cloud Storage.
- Mobile upload service now prefers the authenticated backend chunk transport, reconciles the provider offset when a response is lost, and retries boundedly. It retains the Firebase SDK transfer only as a compatibility fallback when the server explicitly reports resumable upload unavailable or the endpoint is not deployed.
- Added focused API tests for session initialization, status reconciliation, malformed range rejection and provider-acknowledged offset persistence.

Important limitations: API chunk proxying currently buffers one bounded chunk in backend request memory and holds a database row lock while it checks/transfers that chunk. Production load testing, request streaming, lock-duration optimization, provider cancellation/cleanup, full app-restart file fingerprint validation and Android end-to-end tests remain outstanding. The current recovery list can reconcile completed objects; an incomplete transfer after app restart still requires the user to reselect the source file. Do not advertise cross-restart byte resume as complete yet.


## Engineering Update — authenticated resumable upload API

- Registered authenticated start, status and chunk-transfer endpoints for creator upload sessions.
- Every endpoint scopes the session to the authenticated owner and the owner's work, and checks session status and expiry.
- Start is idempotent for an existing provider session and returns only the Nexverse session ID, chunk size, expected size, server-confirmed offset and expiry.
- Status reconciliation queries Cloud Storage and persists its acknowledged offset.
- Chunk transfer validates Content-Length, Content-Range, total size, chunk bounds and current provider offset. It persists only the offset returned by Cloud Storage.
- Provider session URI and ciphertext remain server-side and are excluded from API responses.
- API tests now include mocked session creation, status reconciliation, malformed range rejection and provider-acknowledged chunk transfer.
- The mobile client is connected to these endpoints and sends Blob slices so it does not buffer the entire source file in memory. Production server request-body limits, expiry/cancellation race tests, cross-user API tests, Firebase bucket integration and Android restart tests remain outstanding.

- Terminal session hygiene: after verified completion, cancellation, expiry or metadata rejection, the backend clears the encrypted provider session URI and resets its persisted offset/timestamp. The provider URI is not retained beyond the active upload lifecycle.
- Regression coverage verifies completion removes the encrypted bearer credential from the session state and response.


## Latest hardening pass

- Binary chunks are now read from the underlying Django request body after the API has bounded the declared Content-Length; this avoids relying on DRF JSON/form parsers for `application/octet-stream`.
- The API rejects non-final chunks that are not aligned to 256 KiB and rejects chunks larger than the session's configured chunk size before calling Cloud Storage.
- Added regression coverage for misaligned chunks. CI is the source of truth for whether the new request-body path and tests pass.
- The Nexora Office unit-test failures remain isolated in the shared workspace frontend job; they do not fail Nexverse mobile typecheck.


- Retry behavior refinement: transient failures on the backend resumable path now reuse the same Nexverse upload session. The next attempt queries Cloud Storage and continues from the provider-confirmed offset instead of allocating a new object path. The legacy Firebase SDK fallback still receives a fresh session after a failed transfer because a partial object may exist at the previous path.
- If all resumable attempts fail, the pending session metadata is retained for later reconciliation/expiry rather than falsely marking the transfer complete. Automatic selection and fingerprint validation of a local file after process restart are still not implemented.


## Engineering Update — upload cancellation race hardening

- The cancel endpoint now acquires a row-level database lock inside a transaction, using the same locking strategy as resumable status and chunk operations.
- Cancellation changes the session to its terminal expired state and clears the encrypted provider-session URI, acknowledged offset and provider-session timestamp while holding that lock.
- Repeated cancellation of an already expired session remains idempotent and also clears any stale encrypted provider credential.
- Added regression tests for cancellation locking, terminal-state cleanup and repeated cancellation.
- This prevents a cancellation request from racing a chunk/status operation that has already loaded stale session state. It does not revoke the Cloud Storage bearer URI itself; all later application proxy requests remain denied by the terminal session state.
- CI must pass on the PR head before this hardening is considered merged. Firebase bucket integration, Android device tests, proxy streaming/load optimization and automatic file-fingerprint resume after process restart remain release gates.


## Engineering Update — upload completion race hardening

- The completion endpoint now acquires the upload-session row lock inside a database transaction, matching cancellation, resumable status and chunk operations.
- Provider object metadata is checked while the session lock is held. A concurrent cancellation therefore cannot expire the session while completion is verifying and transitioning it to uploaded.
- Repeated completion remains idempotent for already-uploaded sessions, while cancelled/expired sessions are rejected before any provider metadata lookup.
- Added regression coverage for lock acquisition and for refusing completion of a cancelled session without contacting Firebase Storage.
- The trade-off is that the database row lock remains held during the provider metadata request. Measure provider latency and database lock contention under realistic load before production rollout; a future design may use a short-lived verification lease/state transition if this becomes a bottleneck.


## Engineering Update — upload ownership and expiry regression coverage

- Added completion and cancellation regression cases proving a session that is not returned by the owner-scoped query is reported as not found; tests assert both the authenticated owner and work-author ownership filters are applied.
- Added an expired-completion regression case verifying the API transitions the session to the terminal expired state, clears encrypted provider credentials and acknowledged offsets, and does not contact Firebase Storage.
- These are backend API regression tests using the Django test harness and mocked storage/query boundaries. They do not replace an integration test against a real database with concurrent transactions or a configured Firebase bucket.


## Engineering Update — bounded-memory mobile upload reads

- Nexverse mobile now opens native local files through the Expo SDK 54 FileSystem `FileHandle` API and reads only the requested upload chunk at its byte offset. The authenticated resumable transport no longer calls `fetch(uri).blob()` or keeps a full-file Blob in memory on Android/iOS.
- The browser path retains Blob slicing. The legacy Firebase SDK compatibility fallback still materializes a full Blob because `uploadBytesResumable` requires a Blob-like payload; this allocation is now limited to the explicit fallback path when the backend resumable endpoint is unavailable.
- File handles are closed in a `finally` block, and each native chunk read verifies the exact requested byte count. The Expo FileSystem dependency is pinned to the SDK 54-compatible `~19.0.24`.
- This reduces peak memory for the normal authenticated resumable path but is not yet a content fingerprint or automatic source-file recovery implementation. Android/iOS device validation and mobile typecheck are required before release.


## Engineering Update — SHA-256 verified upload recovery

- New upload sessions calculate a full-file SHA-256 using incremental 1 MiB reads backed by Expo FileSystem FileHandle on Android/iOS and Blob slices on web. Fingerprinting does not materialize the full file in memory.
- The bounded AsyncStorage recovery record now stores the digest and MIME type alongside session ID, work ID, expected byte size and expiry. Legacy records without a digest remain readable but cannot resume; they can still be reconciled if the object had already completed.
- Upload Center lists pending sessions. The creator can reselect the source file; the client verifies byte size, MIME type and SHA-256 before calling the authenticated resumable API to reconcile the provider-confirmed offset and continue the same session.
- The source is hashed again after transfer and before completion, preventing a file that changes during upload from being finalized.
- Resume is restricted to the backend resumable transport. It does not fall back to a new Firebase SDK upload for an existing session.
- This is client-side source identity verification. The digest is not yet persisted/verified by the backend against the completed Cloud Storage object; backend checksum binding, automated mobile tests, and Android/iOS device validation remain release gates.


## Backend checksum binding

- New upload session creation accepts an optional lowercase SHA-256 source digest and persists it in `expected_sha256`. The mobile upload client sends its incremental fingerprint when creating the session.
- Before finalizing a session, the backend validates object size and MIME type, then streams the completed Firebase Storage object in bounded 1 MiB reads and calculates SHA-256.
- A mismatch moves the session to `REJECTED`, clears encrypted resumable credentials and prevents asset processing. A checksum read/provider failure returns a retryable service error without marking the upload complete.
- Legacy sessions without a declared digest retain the previous metadata-only completion behavior.
- The checksum verification adds one full object read at completion (up to the 50 MB upload limit); measure Firebase download cost and completion latency before production rollout.
- Firebase SDK fallback retries now preserve the original SHA-256 digest when creating a replacement session, so the backend checksum contract remains intact across retries.
- Added a focused backend regression test that exercises the bounded-memory object hashing helper and its 1 MiB stream configuration.
- Completion verification now uses a short database lease: the session transitions from `created` to `verifying` under a row lock, then Firebase metadata and SHA-256 reads run outside the transaction. A second short transaction finalizes only if the lease token still matches.
- Cancellation can invalidate an in-flight verification lease. A verifier that returns after cancellation cannot transition the session to uploaded/rejected. Concurrent completion requests receive an in-progress conflict rather than duplicating the provider read.
- Verification leases expire after 10 minutes and can be reclaimed on a later completion attempt if a worker died. The old verifier is fenced by its replaced token.
- Added backend regression coverage for active lease conflicts, abandoned lease recovery, cancellation during verification and bounded streaming reads. These tests use mocked provider/database boundaries; real PostgreSQL concurrency and Firebase integration are still release gates.


## Engineering Update — Creator chapter edit conflict protection

- Chapter API payloads now include an `updatedAt` version token.
- Creator chapter PATCH accepts `expectedUpdatedAt`; the backend locks the owned work and chapter in a transaction, then rejects stale editor versions with HTTP 409 and code `CHAPTER_VERSION_CONFLICT`.
- The mobile Chapter Studio sends the version it loaded. On conflict it preserves the local draft and exposes an explicit, confirmed action to reload the server copy rather than silently overwriting either version.
- Added API regression tests for stale-version rejection and current-version updates.
- This is optimistic concurrency protection, not autosave or revision history. Those remain separate work.
- Verification for this change must be recorded from CI; no local Django or Expo command was executed through the GitHub connector.


## Creator autosave and chapter revision history

- Chapter Studio debounces local edits and sends a chapter update after 1.6 seconds without typing. The existing optimistic-concurrency token remains active; a 409 conflict pauses autosave and preserves the local draft.
- Each successful chapter edit stores the previous chapter content as an immutable, creator-owned revision. The revision list is limited to the latest 50 records per chapter in the API response.
- Creators can inspect the five newest revisions in Chapter Studio and restore one. Restore first snapshots the current chapter, checks the current version token, and is allowed only while the work remains an editable draft.
- This is server-backed revision history, not collaborative editing or automatic background/offline sync. Local mobile draft recovery is available on the same device; cross-device draft synchronization remains future work.

## Creator Studio draft safety and revision recovery

- Chapter edits are persisted to the device's private AsyncStorage after a short debounce and are synchronized to the Django API after 1.6 seconds of inactivity.
- A successful server save clears the matching local draft. If the app closes or the network fails before synchronization, the local draft is offered when the same work and chapter are opened again.
- A local draft records the server version (updatedAt) it was based on. If that version has changed, recovery is marked as a conflict and autosave remains paused; the editor does not silently overwrite a newer server version.
- Local draft records contain chapter text and metadata only. Firebase access tokens, upload bearer credentials and other authentication secrets are never stored in this draft record.
- The Chapter Studio exposes paginated revision history (two entries per native alert page) and explicit restore confirmation. The server snapshots the current chapter before restoring an older revision.
- Local drafts are device-local, not encrypted end-to-end or synchronized across devices. Users should avoid using shared devices for sensitive unpublished manuscripts and should keep an independent backup for critical work.
- Revision history cleanup is available through `python manage.py cleanup_nexverse_chapter_revisions`. It defaults to a dry run; pass `--execute` to soft-delete eligible records. The default policy considers revisions older than 365 days and always preserves at least the newest 20 active revisions per chapter. Use `--retention-days`, `--keep-per-chapter`, and `--batch-size` to tune the run. Soft-deleted revisions are hidden from the creator history and cannot be restored through the API; database rows remain available for audit/recovery. Run the command as a scheduled operational task only after reviewing its dry-run output.
- Production rollout still requires Android/iOS restart testing, offline/online transition tests, multi-device conflict tests, and a database migration check against the production database engine.

## Creator Studio revision comparison

- The creator revision comparison endpoint accepts two active revision IDs for the same creator-owned chapter and returns field-level changes plus a line-oriented content diff.
- Chapter title, summary and free-preview status are compared independently. Content rows identify unchanged context, additions and removals with before/after line numbers.
- Chapter Studio's **Bandingkan** action compares the two newest saved revisions. Unsaved local edits disable the action so the comparison always represents server-persisted versions.
- The API rejects malformed IDs, identical revision IDs, revisions owned by another creator, soft-deleted revisions and revisions from another chapter. Inline comparison is limited to 100,000 characters / 2,000 lines per version and at most 800 rendered diff rows.
- Comparison is read-only; restoring a revision remains a separate, explicit action. Large manuscripts beyond the inline comparison limit should be reviewed through an external diff workflow.
