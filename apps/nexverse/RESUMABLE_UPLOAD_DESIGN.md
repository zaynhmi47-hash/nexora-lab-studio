# Nexverse Resumable Upload — Implementation Contract

Status: design contract for the next implementation milestone. This document does not claim byte-level resume is implemented.

## Why the current flow is insufficient

The mobile client currently uses Firebase JS SDK `uploadBytesResumable`. It reports progress and supports pause/resume while its `UploadTask` instance remains alive, but the task's internal upload URL and offset are not a durable public checkpoint that can be serialized and restored after process death. The existing AsyncStorage record only identifies a backend upload session; it cannot continue a partially transferred object.

Do not serialize Firebase SDK private task internals or depend on undocumented SDK exports.

## Target architecture

Use a backend-owned Google Cloud Storage resumable upload session for the already validated Firebase Storage object path.

1. The mobile app creates the existing Nexverse upload session. Django continues to enforce creator ownership, draft-work state, MIME/extension allowlists, size limit, active-session limit and application expiry.
2. An authenticated backend endpoint asks the storage adapter to create (or return) one resumable upload session for that exact bucket/object path, content type and expected size.
3. The backend persists the resumable session URI as a secret, encrypted at rest using a managed key (KMS or equivalent). Never store it as plaintext in ordinary application logs, analytics, or the client AsyncStorage recovery queue.
4. The authenticated creator may request the active upload session URI after an app restart. The backend checks owner, work, status, expiry and object path before returning it. The URI is a bearer capability; it must only be returned over HTTPS to the owning creator and must be redacted from logs.
5. The mobile transport sends sequential byte ranges to the URI. It queries the server-reported offset after an interrupted request instead of trusting its last local progress callback. Only the server's acknowledged byte range is authoritative.
6. On completion, Django verifies actual object size and content type through the storage adapter, then reuses the existing completion/processing pipeline. Malware scanning remains mandatory before an asset can become ready.
7. Cancel and expiry invalidate the application session and schedule cleanup of any incomplete object/session. A new upload must not silently overwrite another creator's object.

## Transfer protocol requirements

- Use the Cloud Storage JSON/XML resumable upload protocol supported by the configured Firebase Storage bucket; verify the exact endpoint, response headers, CORS behavior and authentication path against the target project before enabling it.
- Session URIs are bearer credentials. The Cloud Storage documentation explicitly warns that anyone holding the URI can upload to the target object without further authentication. Never place one in AsyncStorage, crash reports or analytics.
- Send chunks serially and align non-final chunks to the server/provider's reported chunk granularity. Do not hardcode a chunk size until the provider response is validated. The Firebase JS SDK currently uses 256 KiB chunk alignment internally, but that private implementation is not the contract for this custom transport.
- After timeout, disconnect or ambiguous 5xx response, query the provider for the committed range and continue from the returned offset. Never infer committed bytes from the client progress UI.
- Bind the resumable session to one immutable object path, expected size and content type. Do not allow a client to change any of these after session creation.
- Preserve the current 50 MiB limit and 20-minute Nexverse application session expiry unless operations explicitly approves a different policy. Provider session lifetime must not extend the creator's authorization window.

## API contract to implement

- `POST /creator/uploads/{session_id}/resumable-session/`: idempotently create or return the active provider session URI and negotiated chunk granularity.
- `GET /creator/uploads/{session_id}/resumable-session/`: return the active URI only to the owner, plus provider-reported committed offset and total bytes. If the provider session is expired or invalid, return a typed error that requires a new upload session.
- `POST /creator/uploads/{session_id}/resumable-session/cancel/`: invalidate the application session and enqueue incomplete-object cleanup.
- Existing `POST /creator/uploads/{session_id}/complete/` remains the only path that marks the upload verified; it must continue checking provider object metadata.

The session URI must be encrypted at rest. If a managed encryption key is not configured, fail closed and do not fall back to plaintext persistence.

## Required tests before rollout

### Backend
- Owner isolation and cross-work denial for create, recover, status and cancel endpoints.
- Idempotent session creation under duplicate requests and concurrent requests.
- URI encryption/decryption and key-rotation behavior; ensure logs never contain the URI.
- Offset reconciliation for no bytes, partial chunk, final chunk, interrupted request and provider 5xx.
- Expired provider session, expired Nexverse session, cancelled session and orphan cleanup.
- Completion rejects wrong size/content type and preserves malware processing gates.

### Mobile
- Upload in multiple chunks and display acknowledged progress.
- Kill/relaunch app during a chunk; recover the same backend session and continue from provider offset.
- Switch network during a chunk; reconcile offset before retry.
- Re-select a different local file after restart; reject it if size or content identity does not match the original upload.
- Cancel during transfer and verify backend cleanup.
- Account switch; never expose another user's session URI.

### Release gate
Do not describe the feature as resumable across restarts until the Android device tests above pass against the configured Firebase project. Keep the current bounded retry/reconciliation flow as fallback until the new transport is proven.
