# Nexverse Creator Upload Foundation

## Mobile configuration

Nexverse reuses the Firebase default app initialized by Nexora Core. Configure the existing
Expo public Firebase values, including `EXPO_PUBLIC_FIREBASE_STORAGE_BUCKET`, and
`EXPO_PUBLIC_NEXORA_API_URL`. Do not commit service-account credentials or private keys.

Install the Expo SDK 54-compatible document picker from the mobile workspace:

```bash
pnpm --filter nexverse-mobile exec expo install expo-document-picker
pnpm --filter nexverse-mobile typecheck
```

## Django configuration

The API uses the existing lazy Firebase Admin registry. Configure the server environment with
`FIREBASE_PROJECT_ID`, `FIREBASE_STORAGE_BUCKET`, and either application-default credentials
or a protected `FIREBASE_CREDENTIALS_FILE` path. Never expose the service-account file to the
mobile app or commit it.

Apply migrations from `services/nexora-api` after confirming the migration graph:

```bash
python manage.py showmigrations nexverse
python manage.py migrate nexverse
python manage.py test apps.nexverse
```

## Upload protocol

1. Authenticated creator requests a session from
   `POST /api/v1/nexverse/creator/works/{work_id}/uploads/`.
2. Django checks work ownership, draft state, Firebase identity link, MIME/extension pair,
   file size (maximum 50 MiB), and creates a 20-minute session.
3. The mobile app uploads directly to Firebase Storage at the returned `storagePath`.
4. Mobile calls `POST /api/v1/nexverse/creator/uploads/{session_id}/complete/`.
5. Django reads the object metadata through the provider-neutral Firebase storage adapter and
   marks the session uploaded only when size and content type match.
6. The creator explicitly starts inspection with
   `POST /api/v1/nexverse/creator/uploads/{session_id}/process/`.
7. Django downloads the private object through the storage adapter, validates file signatures,
   checks bounded EPUB archive structure, verifies image decoding/dimensions, and extracts basic
   metadata. The resulting state is `ready`, `rejected`, or retryable `failed`.

The current status `uploaded` means the object has been verified against its session metadata;
it does **not** mean malware scanning, document extraction, moderation, or publication is complete.
Uploaded objects remain private. Reader delivery and publisher access must use a separate
authorization path (for example short-lived signed URLs).

## Manuscript-to-chapter pipeline

After a manuscript reaches `ready`, the creator can request a private extraction preview:

`GET /api/v1/nexverse/creator/uploads/{session_id}/extract/`

- EPUB extraction follows the package spine order and reads bounded XHTML/text content.
- TXT extraction normalizes whitespace and detects common Indonesian/English chapter headings
  (BAB, CHAPTER, BAGIAN, PROLOG, EPILOG, and related headings). If no heading is detected,
  the text is offered as one editable section.
- The preview is a proposal only. It does not create chapters or modify the work.
- The mobile review screen allows editing titles/content, reordering, and removing proposed
  sections before the creator confirms import.
- Confirmed import uses
  `POST /api/v1/nexverse/creator/uploads/{session_id}/chapters/`. It creates draft chapters
  inside one database transaction, assigns numbers after existing chapters, and records imported
  chapter IDs on the upload session to prevent duplicate imports on retry.
- Imported chapters remain draft and are not automatically published or exposed to readers.
- PDF extraction uses pypdf for embedded text and bounded Tesseract OCR for sparse-text/scanned pages. The isolated parser enforces a 50 MiB source limit, 500-page limit, 500,000 characters per page, 20-million total extracted characters and a 90-second process timeout. OCR-specific limits and host dependencies are documented in Scanned PDF OCR operations.

Deploy Storage rules only after confirming the Firebase project and bucket:

```bash
firebase deploy --only storage --project nexora-73cfa
```

## Current limitations

- 50 MiB per file; resumable Firebase Storage upload is enabled on the client.
- Manuscripts: PDF, EPUB, TXT. Covers: JPEG, PNG, WEBP. Attachments: PDF, JPEG, PNG.
- Asset validation now runs through a durable database-backed job queue. Start a worker with `python manage.py run_nexverse_asset_worker --limit 20`; schedule it as a separate long-running/periodic process in deployment. The API only enqueues work and returns HTTP 202. The worker uses a 15-minute lease, recovers stale processing jobs, retries transient failures with exponential backoff, and marks a session failed after five attempts. ClamAV malware scanning is a prerequisite in this worker path; this queue still does not provide moderation approval or publication.
- TXT extracts UTF-8 word/character counts and a short private preview; EPUB checks ZIP limits,
  safe paths, the EPUB mimetype/container/package, and title metadata; PDF checks basic header/end
  markers; images are decoded and checked for dimensions.
- Upload Center shows per-asset processing state, metadata, validation errors, retry, and the
  manuscript review action for ready PDF/EPUB/TXT files. Bounded OCR is integrated in the separate
  manuscript extraction worker. Secure preview delivery and media transcoding remain subsequent work; malware scanning is enforced before an asset can become ready.


## Creator Chapter Studio

- The mobile Creator Studio links each work to a dedicated Chapter Studio screen.
- Authors can select a chapter, edit its title, summary, body, and free-preview flag, then explicitly save changes through the existing owner-scoped chapter PATCH endpoint.
- A local reader-style preview renders the current editor buffer. It is private to the creator and does not call public reader delivery or expose draft content to readers.
- Draft chapter ordering is persisted through
  `PUT /api/v1/nexverse/creator/works/{work_id}/chapters/order/`. The API locks the owned work, requires the complete unique chapter ID list, blocks submitted/published works and published chapters, and uses temporary chapter numbers inside a transaction to avoid unique-number collisions during swaps.
- Editing and reordering remain unavailable after submission or publication; an explicit revision workflow is required before modifying published content.
- This stage does not implement autosave, collaborative editing, version history, offline conflict resolution, or a revision/publishing workflow. Saving remains creator-triggered.


## Concurrent processing protection

- The processing endpoint claims an eligible `uploaded` or `failed` session with a conditional database update.
- Only one request can transition a given session to `processing`; subsequent requests while processing receive HTTP 202 with the current session state and reuse the existing job.
- This protects against duplicate creator taps, network retries and concurrent requests starting duplicate work against the same private object.
- The conditional claim prevents duplicate transitions; the durable job queue and separate worker are documented below.


## Expired upload recovery and object cleanup

- Mobile closes a newly created upload session when the local file cannot be read, its size changes, the Firebase transfer fails, or the creator cancels. If the cancellation API is unreachable, the session remains bounded by its 20-minute expiry.
- The Django management command `cleanup_nexverse_uploads` transitions stale `created` sessions to `expired`, waits through a configurable grace period, and removes any corresponding private Firebase Storage object. It only targets `expired` sessions; verified `uploaded`, `processing`, `ready`, and `failed` assets are not deleted.
- The cleanup command is bounded with `--limit`, supports `--dry-run`, checks object existence before deletion, and leaves database records as audit history. Failed Storage operations are logged for a later retry.
- Run a preview from `services/nexora-api` with `python manage.py cleanup_nexverse_uploads --dry-run`; execute with `python manage.py cleanup_nexverse_uploads`. Production deployment must schedule this command periodically (for example, an operations cron or existing scheduler); no scheduler has been configured by this code change.
- This cleanup is a retention/recovery mechanism, not resumable cross-process upload recovery. The current mobile client restarts a failed transfer as a new session.

## Asynchronous asset processing

- `NexverseAssetProcessingJob` is a one-to-one durable job record for each upload session. The migration backfills legacy sessions already marked `processing` so they can be recovered by the worker.
- `POST /creator/uploads/{session_id}/process/` is owner-scoped and idempotent while a job is active. It atomically claims only `uploaded` or retryable `failed` sessions, queues one job, and responds with HTTP 202. The session remains `processing` while the job is queued or running.
- Run one worker batch from `services/nexora-api` with `python manage.py run_nexverse_asset_worker --limit 20`. Tune `--max-attempts` and `--lease-minutes` for deployment. The command does not run automatically; production must schedule or supervise it.
- Transient storage/worker exceptions are retried with exponential backoff. Structural validation errors and verified size mismatches are terminal and move the upload to `rejected`. Exhausted transient failures move the upload to `failed`, which the creator can retry from Upload Center.
- The creator-owned upload library includes safe job telemetry: queue state, attempt count, next eligible time, active lease time and completion time. It intentionally does not expose raw worker exception strings or internal storage details.
- Upload Center polls the creator-owned upload library while an asset is `processing`, without repeatedly replacing the visible library with a loading screen. It distinguishes queued jobs from active worker execution and displays the attempt count and final validation result when the worker updates the session.
- The queue uses database row locking (`select_for_update(skip_locked=True)`) and a per-claim UUID fencing token. Every completion, rejection and retry update is conditional on the worker still owning that token, so a worker whose lease expired cannot overwrite the result from a newer claim.
- Lease expiry can still cause duplicate computation if an old worker is stuck in a long storage/inspection call; fencing prevents stale writes, not duplicate CPU/storage work. Keep processing bounded and tune the lease above expected processing duration. Use a production database with row-lock support such as PostgreSQL before running multiple worker processes; use a single worker process in SQLite development environments. No Celery/Redis dependency was introduced.
- The asset-validation worker runs a ClamAV scan before structural validation. It does not provide OCR, transcoding, publication approval, or reader delivery. Manuscript OCR runs in the separate extraction worker.

## Worker lease heartbeat

- A claimed processing job refreshes `locked_at` periodically while Storage download and asset inspection are running. The heartbeat uses a separate Django database connection and closes old connections around its thread lifecycle.
- Lease refresh is conditional on both `status=processing` and the exact `claim_token`. A stale worker therefore cannot refresh a replacement worker's lease; finalization remains fenced by the same token.
- The heartbeat interval is bounded to at most 60 seconds and at most one third of the configured lease. The worker stops and joins the heartbeat thread after each job attempt.
- The creator upload library already exposes `lockedAt`; mobile now displays the latest worker lease refresh time while processing. This is operational visibility, not a promise that a worker is healthy if its database connection or process has failed.
- Added a focused test for current-token refresh and rejection of a stale token. Django test execution and threaded behavior under the production database still require verification.


### Additional audit correction
- During post-change review, the worker completion counter was found to increment even when claim-token fencing correctly rejected a stale worker's finalization. The counter now increments only when the current claim actually commits the completed state. This keeps the management command's reported completion count aligned with durable database state.


## Queue health inspection

Run from `services/nexora-api`:

```bash
python manage.py inspect_nexverse_asset_queue
python manage.py inspect_nexverse_asset_queue --stale-after-minutes 20 --json
```

The read-only command reports queued, currently eligible, delayed-for-retry, processing, stale-processing, failed and completed job counts, plus the oldest queued and active lease timestamps. The stale threshold is configurable and defaults to 15 minutes. JSON output is intended for deployment monitoring and scheduled health checks.

The command deliberately excludes `last_error`, claim tokens, storage paths, filenames and user identifiers. A stale count is an operational signal, not an automatic retry or mutation; inspect worker/process/database health before taking recovery action. Align the stale threshold with the worker's configured lease and heartbeat interval.


## PDF manuscript processing

- The worker parses PDFs with pypdf and records the document page count and title in the upload metadata. A valid PDF must have a readable structure, at least one page, no more than 500 pages, and be readable without a password.
- The creator extraction endpoint reads embedded text page-by-page and OCRs sparse-text/scanned pages. It caps each page at 500,000 characters and total extracted text at 20 million characters. The existing chapter detector then proposes sections from common Indonesian/English headings; if no heading is detected, it offers the extracted text as one section.
- The mobile manuscript review screen accepts the PDF format and retains the same editable title/body, reorder, remove and explicit save-as-draft workflow used for EPUB/TXT.
- Scanned-page OCR is integrated into the manuscript extraction flow. Results may be incomplete or inaccurate and require creator review. Structural parsing is not malware scanning. All imported chapters remain drafts until the creator explicitly saves and later submits the work for moderation.
- Install the backend parser dependency with the service requirements before running the API or worker: pypdf>=5.0,<7.0.


## Durable manuscript extraction queue

- The creator extraction endpoint now enqueues a one-to-one `NexverseManuscriptExtractionJob` and returns HTTP 202. Repeated start requests reuse the existing job; a failed job can be explicitly retried by starting extraction again.
- Extraction runs in a dedicated worker command, separate from the asset-validation worker: `python manage.py run_nexverse_manuscript_extraction_worker --limit 5`.
- The worker uses database row locks, a fencing UUID, a 15-minute lease with heartbeat, stale-claim recovery and bounded exponential retry (three attempts by default). It downloads the verified private manuscript, extracts PDF/EPUB/TXT chapter proposals, and writes the JSON result to private Storage under `nexverse/manuscript-extractions`.
- The database stores only result object key and byte count, not manuscript text or chapter contents. Result JSON is capped at 8 MiB. Before parsing, the worker rechecks the source SHA-256 recorded by asset validation. The creator GET endpoint verifies the stored byte count and returns proposals only to the owning author.
- Mobile starts the job and polls the owner-scoped endpoint with bounded backoff. It opens the same editable review screen after the worker completes. If polling times out, the job continues and can be reopened later from the Upload Center.
- Queue inspection now includes manuscript extraction queued/processing/stale/failed/completed counts. The worker must be supervised separately in production. The existing asset worker does not process extraction jobs.
- Queue inspection also reports completed extraction results already expired and results expiring within the next 24 hours, so operations can monitor cleanup lag and retention workload.
- Result objects use a claim-specific key to prevent stale workers overwriting newer output. A result object from a worker that loses its fencing claim is deleted best-effort; orphan cleanup still needs operational monitoring.


## Manuscript extraction result retention and integrity

- Completed extraction results now store a SHA-256 digest, byte count and expiry timestamp. The worker sets a 30-day retention period when it commits a completed result.
- The owner-scoped GET endpoint rejects expired or already-cleaned results with HTTP 410 (MANUSCRIPT_RESULT_EXPIRED). Before returning a result, it verifies the byte count, 8 MiB maximum and SHA-256 digest. A mismatch or unavailable object returns a generic 503 response; internal storage details are not exposed.
- Run a non-mutating preview from services/nexora-api with python manage.py cleanup_nexverse_manuscript_results --dry-run. Execute cleanup with python manage.py cleanup_nexverse_manuscript_results. The command supports --limit and --grace-hours, deletes only completed result objects whose recorded expiry has passed, and clears the object pointer while preserving the completed job and expiry metadata for audit.
- Schedule the cleanup command in production. The storage adapter currently exposes object-level exists, download and delete, but no prefix-list operation; this stage therefore does not claim to sweep unreferenced claim-specific orphan objects. Best-effort stale-worker deletion and operational monitoring remain necessary.
- The 30-day period is a retention policy for temporary extraction previews, not a permanent manuscript archive. Authors should explicitly import desired chapters into their draft work before the result expires; they can start extraction again if needed.
- Manuscript parsing now runs in a separate Python child process with a hard 90-second wall-clock timeout. The parent worker terminates a timed-out child, records the attempt as a transient failure, and uses the existing bounded retry/backoff policy. The child process also enforces the 50 MiB input and 8 MiB serialized-output limits; subprocess invocation does not use a shell. This is a time bound, not an OS-level memory/CPU quota or malware sandbox; ClamAV scanning remains a separate prerequisite.


## Scanned PDF OCR operations

- OCR runs inside the existing isolated manuscript parser child process. It is applied only to pages whose native extracted text is shorter than 40 characters; pages with normal embedded text bypass OCR. This supports scanned-only and mixed digital/scanned PDFs.
- Install the Python packages from `services/nexora-api/requirements.txt` and install the Tesseract system executable plus language packs on every extraction worker. The Python package `pytesseract` does not install the Tesseract executable.
- Default language is `eng+ind`, configurable through `NEXVERSE_OCR_LANG`. Ensure both language packs exist on the host or configure an available language. Missing Tesseract is a terminal configuration error; transient engine failures are retried by the existing extraction queue.
- Resource limits are 50 OCR pages, 144 DPI, 16 million rendered pixels per page, 10 seconds per page, 50 MiB input and 90 seconds total child-process wall time. The parser rejects documents exceeding the OCR page cap instead of silently omitting scanned pages.
- OCR output is an editable draft proposal, not trusted publication content. Image-only pages with poor scan quality may still produce empty or inaccurate text. Human review remains mandatory.
- The 90-second process timeout is not an OS memory/CPU quota or a malware sandbox. Deploy extraction workers with container/process memory and CPU limits. ClamAV is an upload gate, not a substitute for sandboxing.


## Upload malware scanning and quarantine

- Every new upload is processed through ClamAV before structural validation can mark the session `ready`. The worker uses the ClamAV TCP `INSTREAM` protocol and streams bounded chunks; it does not write uploaded content to a local temporary file.
- Configure the private ClamAV daemon connection on every asset worker: `NEXVERSE_CLAMAV_HOST`, `NEXVERSE_CLAMAV_PORT` (default 3310), and `NEXVERSE_CLAMAV_TIMEOUT_SECONDS` (default 60; allowed 1–180). The scanner defaults to `127.0.0.1` and fails closed when the daemon is unreachable, times out, or returns an invalid response. Such failures are retried by the durable asset queue; they are never interpreted as a clean verdict.
- An infected verdict permanently rejects that upload session and records only the safe verdict state, timestamp and engine name. Signature names, raw scanner responses and file bytes are not exposed through the creator API. The original object remains in private Firebase Storage and is not delivered to readers.
- Upload Center exposes the scan state: pending, scanning, clean or infected. The asset reaches `ready` only after a clean scan and successful structural validation. Manuscript extraction and chapter import both require a clean scan.
- Existing `ready` uploads from before this feature are marked `legacy_unscanned` by migration. They cannot be extracted/imported until their owner starts a rescan from Upload Center. The rescan uses the same durable queue and fail-closed gate.
- Deploy ClamAV as a private service on the same internal network as the backend workers. Do not publish port 3310 to the public internet. Keep `freshclam` signature updates enabled and monitor daemon health. Verify worker connectivity with `python manage.py check_nexverse_malware_scanner` from `services/nexora-api`; this performs a harmless INSTREAM health scan and fails the command if ClamAV cannot return a clean verdict.
- ClamAV's default stream/file limits may be below Nexverse's 50 MiB upload cap. Configure `StreamMaxLength 55M`, `MaxFileSize 55M` and `MaxScanSize 100M` (or stricter values compatible with your deployment) and test with the actual ClamAV image/configuration. Keep resource limits on the ClamAV container.
- ClamAV scanning is one security layer, not a guarantee that a file is harmless. Structural parsing limits, private Storage rules, creator review, publication moderation and server-side authorization remain mandatory.


## Secure asset delivery and preview

- The upload-session creation response returns `storagePath` only because the mobile client needs it for the direct Firebase upload. The creator upload library, completion response, processing response and preview response do not expose the internal object path.
- `GET /api/v1/nexverse/creator/uploads/{session_id}/preview/` is authenticated and owner-scoped. It issues a five-minute Firebase signed GET URL only when the asset belongs to the requesting creator, is `ready`, and has a `clean` ClamAV verdict.
- The mobile Upload Center exposes inline preview for PDF and image assets through the short-lived URL. EPUB and TXT remain on the manuscript extraction/review flow; they are not advertised as inline previews.
- Missing ownership, deleted assets, legacy-unscanned files, infected files, and assets not yet ready do not receive a URL. Provider failures return a generic unavailable response without leaking Storage paths or provider errors.
- Signed URLs are bearer capabilities until expiry. Do not log or persist them. For highly sensitive content, a future authenticated streaming proxy or CDN tokenized delivery layer may be preferable; this endpoint is currently creator-preview only and does not replace reader publication/entitlement delivery.


## Reader document delivery

- Published work detail reports `documentAvailable` only when a ready, malware-clean PDF or EPUB manuscript source exists for that work.
- On moderation approval, the transaction clears previous source markers. The publisher must explicitly inspect the clean source through the moderator preview route and enable “Terbitkan file PDF/EPUB untuk pembaca”; otherwise only chapter text is published. Later uploads and legacy assets remain private until they pass a new review.
- `GET /api/v1/nexverse/works/{work_slug}/document/` checks that the work is public, approved and published, then issues a five-minute Firebase signed URL only when every published chapter is readable by the requesting account. Anonymous readers can receive a document only when every published chapter is marked free preview; signed-in readers must hold active paid entitlements for every remaining chapter.
- The endpoint never exposes the Storage object path and sends `Cache-Control: private, no-store`. A missing object, unscanned/ infected source, unpublished work, or incomplete entitlement set cannot receive a URL.
- The mobile work detail screen offers a PDF/EPUB handoff when a clean published document is available. The short-lived URL opens in a compatible external viewer on the device. Chapter text, including EPUB-derived chapter proposals after creator review and publication, continues to use the in-app reader with synchronized reading progress.
- This milestone does not yet embed a native PDF/EPUB rendering engine inside the app. External viewer behavior depends on installed device applications; signed URLs remain bearer links until expiry and must not be logged or persisted.


## OCR worker deployment preflight

Before enabling scanned-PDF extraction on a worker image, run:

```bash
python manage.py check_nexverse_ocr
python manage.py check_nexverse_ocr --json
```

The command verifies that `pypdfium2` and `pytesseract` can be imported, the Tesseract executable responds, and every language configured in `NEXVERSE_OCR_LANG` is installed. The default language set is `eng+ind`. A missing executable or language pack returns a failing command status; do not treat a worker as OCR-ready merely because the Python packages are installed. The report contains package/readiness metadata only and does not emit environment secrets or raw subprocess diagnostics.

The OCR readiness check is an operational preflight, not a live end-to-end PDF test. Run it in the same container/image and environment used by the extraction worker. A deployment should still execute a controlled scanned-PDF fixture through the worker and monitor processing time and memory.


## Reader position bookmarks

- Authenticated readers can create a private bookmark at a character offset within a published chapter they are currently entitled to read. The API validates the chapter's publication state, work visibility, entitlement and offset against the chapter body length.
- `GET /api/v1/nexverse/reader/position-bookmarks/` lists up to 100 of the account's still-readable bookmarks. `POST` on the same route accepts `chapterId`, `positionChars` and an optional `label` (maximum 100 characters). `DELETE /api/v1/nexverse/reader/position-bookmarks/{bookmark_id}/` is owner-scoped.
- Position bookmarks are separate from the existing work-level library bookmark and reading-progress checkpoint. Removing a position bookmark does not remove the work from the library or change reading progress.
- The mobile reader can save a point at the current scroll position, jump back to saved points in the open chapter and remove them. The character offset maps to a proportional scroll location because native text layout differs across screen sizes and font settings; it is not a physical PDF page number.
- PDF/EPUB external-viewer page synchronization remains unimplemented. Do not report text character offsets as document page positions.


## Reader document metadata contract

- The published-document endpoint now returns a safe metadata subset alongside its five-minute signed URL: detected publication format (PDF/EPUB), sanitized title, validated PDF page count (1–500 when present), and uploaded byte size.
- The page count is read only from the server-side asset inspection metadata. Invalid, missing, boolean or out-of-range values are returned as `null`; the API never trusts a page count supplied by the mobile client.
- The mobile work detail validates the format and URL before opening the signed link, then displays the returned document title, format, page count and size. It tells the reader to request a fresh URL from the work page after expiry rather than storing a bearer URL.
- This improves document discovery and delivery feedback; it does **not** embed a PDF/EPUB renderer. The current mobile app still delegates actual rendering to an installed viewer. In-document page progress, page bookmarks and offline caching remain unimplemented until a compatible embedded rendering stack is selected and built for the app's native targets.
- Signed URLs remain short-lived bearer capabilities. Do not persist or log them.


## PDF page progress and page bookmarks API

- Added authenticated PDF page-progress endpoints: `GET/PUT /api/v1/nexverse/reader/documents/{document_id}/progress/`. The client sends only `currentPage`; the server derives total pages and percentage from the clean, approved source's inspected metadata.
- Added page-bookmark endpoints: `GET/POST /api/v1/nexverse/reader/documents/{document_id}/page-bookmarks/` and owner-scoped `DELETE /api/v1/nexverse/reader/documents/page-bookmarks/{bookmark_id}/`.
- These endpoints are PDF-only because EPUB reading positions are based on spine/chapter/CFI locations, not a stable page number. EPUB location persistence must use a separate location model after selecting the EPUB engine.
- Progress and page bookmarks require the published clean source and full entitlement to every published chapter. Page values are range-checked against server metadata; the client cannot inflate page count or percentage.
- Mobile reading service functions now expose these APIs. The work detail fetches and displays the last synchronized page when an authenticated reader opens a PDF. These are contracts for the upcoming embedded PDF renderer; current external viewer handoff does not emit page-change events, so progress is not updated automatically and the external viewer cannot be commanded to jump to that page.


## PDF page bookmark controls

- The work detail screen can now list, add and remove account-scoped PDF page bookmarks after the reader obtains a fresh published-document access grant.
- A reader enters a whole-number page within the server-validated PDF page range. The API rejects booleans, floats and non-digit strings instead of coercing values such as `12.5` to page 12.
- Page bookmarks are reference markers only. Because PDF rendering still occurs in an external viewer, Nexverse cannot observe the viewer's current page, automatically update page progress, or navigate the viewer to a saved bookmark. The reader must select the saved page manually in that viewer.
- EPUB bookmarks remain out of scope for this page-number model; EPUB requires a stable spine/CFI location contract.
- Verification pending: run the focused Django parser tests, migration checks, mobile typecheck and Expo native build in the Codespace.


## Idempotent PDF page bookmarks

- A page bookmark is unique per account, published PDF document and page number. Repeated save requests do not create duplicate rows.
- Saving an existing page can update its optional label; omitting the label preserves the existing label.
- The mobile screen supports an optional 100-character label so readers can identify a saved passage without depending on viewer navigation.
- Migration `0019` adds the database uniqueness constraint. Existing duplicate rows, if any, must be deduplicated before applying this migration; the current feature was introduced in migration `0018`, so production rollout must confirm the database has no duplicate tuples first.


## PDF reading-state consistency

- The PDF progress endpoint now compares saved progress against the latest server-inspected page count. If the source metadata changes and the saved page is no longer valid (or the stored page-count snapshot differs), the API returns no resumable position and sets `staleProgress: true`; the next valid progress save replaces the stale snapshot.
- PDF page-bookmark listing filters out markers beyond the latest page count. The database rows are retained for audit/recovery rather than silently deleted when document metadata changes.
- New regression tests cover stale progress and out-of-range bookmarks after a page-count change. These tests are source-level additions and have not been executed in this environment.


## Mobile stale PDF progress handling

- The mobile reading service now models the backend `staleProgress` response explicitly. The work detail screen does not present an outdated page as a resume position and instead tells the reader that the previous position is no longer valid after the source page-count metadata changed.
- The embedded PDF viewer remains a separate integration milestone. The current Nexverse mobile package does not declare `react-native-webview`; do not add it without installing the SDK-compatible native dependency and regenerating `pnpm-lock.yaml` in the Codespace. External-link rendering remains in place until that native dependency and build are verified.
