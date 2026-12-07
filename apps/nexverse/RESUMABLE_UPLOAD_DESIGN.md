# Nexverse Resumable Upload — Implementation Contract

## Current verified status — 7 December 2026

The authenticated backend-proxy start/status/chunk flow and mobile chunk transport are implemented in PR #70 and merged to `main`. The backend keeps the Cloud Storage resumable-session URI encrypted and server-side; the mobile client receives only safe session metadata and provider-confirmed offsets. Completion/cancellation/expiry hygiene clears the encrypted bearer credential.

Verification on the final PR head:
- Backend CI: passed, including Django checks, migration consistency/application, Ruff and backend tests.
- Nexora API Guardrails: passed.
- Dependency Boundaries: passed.
- Nexverse mobile typecheck: passed.
- Day-Date Date Planner CI: passed.
- Shared Frontend CI: failed only in the separate Nexora Office web unit-test job; Nexverse mobile typecheck passed.

This is not yet a production rollout sign-off. The backend proxy buffers a bounded chunk (up to 5 MiB) and holds a database row lock during provider calls. Firebase bucket/service-account integration and Android end-to-end tests, production load/streaming optimization, provider-side orphan cleanup, and content-fingerprint-based automatic resume after app restart remain outstanding. The current recovery flow can reconcile an object that completed before restart; an incomplete transfer still requires the user to reselect the source file.

The provider session URI remains a bearer credential: it must never be returned to mobile, persisted in AsyncStorage, or written to logs. Configure the encryption key from a secret manager and exact verified provider hosts only. Key rotation/keyring support is not implemented; keep the key stable while active encrypted sessions may exist.

Byte-level resume across app restarts is not complete.

## Implementation status — encrypted session state foundation

Implemented in the current backend branch:

- Added encrypted provider-session URI storage and server-acknowledged offset/chunk metadata fields to the existing Nexverse upload-session model, with migration `0020_nexverse_resumable_upload_state`.
- Added Fernet-based encrypt/decrypt helpers. The helper fails closed when the encryption key is missing or malformed; plaintext fallback is not permitted.
- Provider session URIs are accepted only over HTTPS, without embedded credentials or fragments, and only for exact hosts listed in `NEXVERSE_RESUMABLE_ALLOWED_HOSTS`. This allowlist is also an SSRF boundary for the future proxy transport.
- Added `NEXVERSE_RESUMABLE_ENCRYPTION_KEY` configuration and an explicit `cryptography` dependency.
- Added focused tests for missing/invalid keys, ciphertext round-trip/tampering, HTTPS enforcement and host allowlisting. These tests have been authored but have not yet been executed in this environment.

Deployment requirements:

- Inject a dedicated Fernet key through the deployment secret manager as `NEXVERSE_RESUMABLE_ENCRYPTION_KEY`; generate it with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Never commit the value or put it in client configuration.
- Set `NEXVERSE_RESUMABLE_ALLOWED_HOSTS` to the exact provider upload host(s) verified against the configured Firebase Storage bucket. Do not use wildcards.
- Keep the key stable while any session encrypted with it can still be active. Key rotation/re-encryption support is not implemented yet; coordinate rotation only after active sessions have expired or add a versioned keyring first.
- The migration must be applied before using the new fields.

Implemented after the encrypted state foundation: a backend-only Google Cloud Storage transport adapter that creates sessions with a create-only generation precondition, encrypts/validates the provider URI before returning, queries provider offsets, and proxies bounded chunk requests with 256 KiB alignment checks. Mocked adapter tests cover session creation, status offsets, chunk ranges and invalid offsets. The adapter is not yet wired into authenticated Nexverse API endpoints; server-side owner/expiry/cancellation checks, request-body limits, endpoint-level tests, mobile chunk transport and device tests remain outstanding. The encrypted fields are still not used by a live endpoint.


## Why the current flow is insufficient

The mobile client currently uses Firebase JS SDK `uploadBytesResumable`. It reports progress and supports pause/resume while its `UploadTask` instance remains alive, but the task's internal upload URL and offset are not a durable public checkpoint that can be serialized and restored after process death. The existing AsyncStorage record only identifies a backend upload session; it cannot continue a partially transferred object.

Do not serialize Firebase SDK private task internals or depend on undocumented SDK exports.

## Critical security constraint

A Cloud Storage resumable session URI is a bearer credential: possession is sufficient to upload to its target object without another application authentication check. Cloud Storage documents that resumable sessions can remain valid for up to one week. Nexverse's current application upload session expires after 20 minutes.

Therefore, the session URI MUST NOT be returned to the mobile client. Returning it would allow a client holding a copied URI to continue uploading after Nexverse has expired or cancelled the application session. An application-level expiry check cannot revoke a provider URI already disclosed to a client.

The backend must retain the provider URI encrypted at rest and proxy every status query and chunk transfer. Each proxy request re-authenticates the Nexora user and verifies owner, work, session status, expiry, immutable object path, expected size and content type before contacting Cloud Storage. This adds backend bandwidth and request cost, but preserves Nexora's authorization boundary. If proxying is not acceptable operationally, byte-level resume must remain disabled until a provider with revocable, appropriately scoped short-lived upload capabilities is selected.

## Target architecture

Use a backend-owned Google Cloud Storage resumable upload session for the already validated Firebase Storage object path, with no provider bearer URI exposed to the app.

1. The mobile app creates the existing Nexverse upload session. Django continues to enforce creator ownership, draft-work state, MIME/extension allowlists, size limit, active-session limit and 20-minute application expiry.
2. An authenticated backend endpoint asks the provider-neutral storage adapter to create one resumable upload session for that exact bucket/object path, content type and expected size.
3. The backend encrypts and stores the provider session URI. Encryption key material must be supplied by managed secret/KMS configuration. Fail closed if encryption is unavailable; never fall back to plaintext.
4. The mobile client requests a transfer operation through authenticated Nexverse endpoints. It never receives or persists the provider URI.
5. Django proxies each chunk and each provider-offset query. Before every operation it rechecks owner, work, status, expiry and the immutable upload metadata. Provider-acknowledged byte offsets are authoritative; local progress is display-only.
6. On completion, Django verifies actual object size and content type through the existing storage adapter, then reuses the existing completion/processing pipeline. Malware scanning remains mandatory before an asset can become ready.
7. Cancel and expiry mark the application session unusable, prevent further proxy operations, and enqueue cleanup of incomplete objects. The provider URI remains server-side and must be redacted from logs and telemetry.

## Transfer protocol requirements

- Use the Cloud Storage JSON API resumable protocol supported by the configured Firebase Storage bucket. Verify endpoint behavior, IAM permissions, CORS requirements (CORS should not be needed for a same-origin backend proxy), response headers and Firebase bucket compatibility against the target project before enabling it.
- Cloud Storage session URIs are bearer credentials and may remain valid longer than Nexverse sessions. Never return them to mobile, place them in AsyncStorage, crash reports, analytics, API error bodies or logs.
- Send chunks serially and align non-final chunks to a 256 KiB multiple. Start with a bounded chunk size appropriate to the current 50 MiB maximum; make it configurable and test memory/request limits. Do not infer acknowledged bytes from client progress callbacks.
- After timeout, disconnect or ambiguous 5xx response, query the provider's committed range server-side and continue from the returned offset.
- Bind the provider session to one immutable object path, expected size and content type. Prevent overwrite by using a create-only generation precondition where supported.
- Preserve the current 50 MiB limit and 20-minute Nexverse application session expiry. Every proxied request must enforce the application expiry even if the underlying provider session remains alive.
- Provider cancellation is not assumed to revoke the URI. Security depends on keeping the URI server-side and refusing all further proxy requests after cancellation/expiry; cleanup removes any incomplete object.

## API contract to implement

All routes are authenticated and owner-scoped. None may return the provider session URI.

- `POST /creator/uploads/{session_id}/resumable-session/`: idempotently create or return safe session state (total bytes, chunk policy, acknowledged offset).
- `GET /creator/uploads/{session_id}/resumable-session/`: return provider-reported committed offset and total bytes after checking the application session is active.
- `PUT /creator/uploads/{session_id}/resumable-session/chunks/`: accept one bounded byte range, validate its start/end/total against provider offset and session metadata, then proxy it to Cloud Storage.
- `POST /creator/uploads/{session_id}/resumable-session/cancel/`: mark the Nexverse session unusable and enqueue incomplete-object cleanup. It does not claim that the provider URI itself was revoked.
- Existing `POST /creator/uploads/{session_id}/complete/` remains the only path that marks the upload verified; it must continue checking provider object metadata.

The server-side provider URI must be encrypted at rest. If a managed encryption key is not configured, fail closed and do not create a resumable provider session.

## Required tests before rollout

### Backend
- Owner isolation and cross-work denial for create, recover, status, chunk and cancel endpoints.
- Idempotent session creation under duplicate and concurrent requests.
- URI encryption/decryption, key rotation and missing-key fail-closed behavior; ensure logs and API responses never contain the URI.
- Offset reconciliation for no bytes, partial chunk, final chunk, interrupted request and provider 5xx.
- Reject out-of-order, overlapping, oversized and mismatched Content-Range requests.
- Expired Nexverse session and cancelled session reject every subsequent proxy request even while the provider URI remains valid.
- Create-only object precondition prevents overwriting another generation/object.
- Completion rejects wrong size/content type and preserves malware processing gates.

### Mobile
- Upload in multiple chunks through the authenticated backend proxy and display acknowledged progress.
- Kill/relaunch app during a chunk; recover the same backend session and continue from provider offset.
- Switch network during a chunk; reconcile offset before retry.
- Re-select a different local file after restart; reject it if size or content identity does not match the original upload.
- Cancel during transfer and verify that subsequent proxy requests are denied.
- Account switch; no account can retrieve another user's session or offset.

### Release gate

Do not describe the feature as resumable across restarts until backend tests, mobile tests and Android device tests pass against the configured Firebase project. Keep the current bounded retry/reconciliation flow as fallback until the proxy transport is proven.


## Implementation status — provider transport adapter

The backend adapter lives at `services/nexora-api/infrastructure/firebase/providers/resumable_storage.py`.

- Session creation uses the official Google Cloud Storage Python client's `Blob.create_resumable_upload_session` method and `if_generation_match=0` to prevent overwriting an existing object generation.
- The adapter immediately validates and encrypts the returned provider URI. Its public return value is ciphertext only.
- Status and chunk operations decrypt the URI only for the backend HTTP call, use HTTPS host validation from the security helper, set explicit timeouts and disable redirects.
- A Cloud Storage `308` response is interpreted using its acknowledged `Range` header; no range means zero committed bytes. `200/201` means the full expected object is committed.
- Chunk writes enforce the caller's expected offset, the configured maximum chunk size and 256 KiB alignment for non-final chunks.
- The adapter deliberately returns safe error messages without provider response bodies or session URI values.

The adapter is now wired through authenticated backend start/status/chunk endpoints, and the mobile upload service uses those endpoints. The provider URI and ciphertext remain server-side. The current implementation is still behind the release gate: production request-body behavior, lock duration, cancellation/cleanup, Firebase bucket integration and Android device tests remain outstanding.


## Authenticated API orchestration and mobile transport

The following API routes are now wired under the existing Nexverse creator upload namespace:

- `POST /creator/uploads/{session_id}/resumable/start/` — idempotently creates the backend-owned Cloud Storage session and returns non-secret session metadata only.
- `GET /creator/uploads/{session_id}/resumable/status/` — asks Cloud Storage for the authoritative acknowledged offset and persists that value.
- `PUT /creator/uploads/{session_id}/resumable/chunks/` — accepts a bounded binary chunk with `Content-Range`, verifies ownership/session/expiry, reconciles provider state, forwards the chunk and persists only the provider-confirmed offset.

All three endpoints require Firebase identity authentication and verify both upload owner and work author. The provider session URI and its ciphertext are never included in responses. Application expiry is checked on every operation, independently of the longer provider session lifetime.

The mobile upload service now attempts this backend path first. It uses the provider-confirmed status after a failed or ambiguous chunk response before retrying, preventing client-side progress from being treated as authoritative. A compatibility fallback to the existing Firebase SDK upload is retained only for deployments that explicitly report the resumable API unavailable or do not yet expose the endpoint.

Current operational caveats:

- The backend proxy currently buffers one chunk (maximum 5 MiB) and holds the upload-session row lock during the provider status/write call. Before production scale, move to a bounded streaming request handler or otherwise prove memory and lock contention under concurrent uploads.
- The application-level session expires after 20 minutes. The provider URI remains encrypted and backend-only.
- Cancellation marks the application session inactive, so subsequent proxy calls are rejected. Provider-side resumable-session cancellation and orphan object cleanup still need a dedicated cleanup job.
- After app restart, the current local recovery metadata can finalize an object that had already completed. It cannot safely resume an incomplete file until the user reselects it and a stable content fingerprint is validated. Full automatic cross-restart byte resume is not yet complete.
- Validate the configured bucket, service account permissions, exact allowed provider hostname and SDK behavior in a non-production Firebase project before enabling this path in production.


## Authenticated API orchestration — implementation stage

The API routes are registered under the creator upload namespace:

- `POST /api/v1/nexverse/creator/uploads/{session_id}/resumable/start/` creates the provider session idempotently and returns only the Nexverse session ID, chunk size, expected size, server offset and expiry.
- `GET /api/v1/nexverse/creator/uploads/{session_id}/resumable/status/` queries Cloud Storage and persists the provider-confirmed offset.
- `PUT /api/v1/nexverse/creator/uploads/{session_id}/resumable/chunks/` accepts a bounded binary chunk and Content-Range header, verifies owner/work/session state and expiry, reconciles provider status before writing, and persists only the provider-acknowledged offset.
- The provider URI and its ciphertext are never included in response payloads.
- The chunk endpoint rejects missing/invalid Content-Length, chunks above the configured 5 MiB limit, malformed Content-Range, mismatched byte counts, total-size mismatches and stale offsets before transfer.
- API tests cover session creation response secrecy, provider offset persistence, malformed range rejection and provider-acknowledged chunk offsets.

The current API orchestration still needs stronger integration coverage for cross-user access, expiry/cancellation races, request-body behavior under the production ASGI/WSGI server, provider errors and full upload completion. The mobile client is wired to the routes and uses Blob slices to bound client memory. Keep the legacy upload path available until real Firebase bucket tests and Android device tests pass.

- Terminal session hygiene: after verified completion, cancellation, expiry or metadata rejection, the backend clears the encrypted provider session URI and resets its persisted offset/timestamp. The provider URI is not retained beyond the active upload lifecycle.
- Regression coverage verifies completion removes the encrypted bearer credential from the session state and response.


## Request-body and chunk-boundary hardening

The authenticated chunk view reads the bounded raw Django request body rather than asking DRF to parse `application/octet-stream` as JSON or form data. It validates declared Content-Length against the actual bytes, rejects chunks larger than the session's configured chunk size, and enforces 256 KiB alignment for non-final chunks before contacting Cloud Storage. The regression suite includes an explicit misaligned-chunk rejection case and a successful mocked binary-chunk transfer.
