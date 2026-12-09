# Nexverse Upload Recovery Policy

Nexora Office evaluates recovery eligibility per transfer incident using the current upload-session lifecycle and the persisted backend-owned provider session.

## Allowed operator action

The only supported recovery action is provider-status reconciliation. It is available only when all conditions hold:

- The incident references a valid existing upload session.
- The upload session remains in `created` state.
- The session has not expired.
- An encrypted backend-owned resumable provider session is present.
- The failure stage is one of resumable initialization, provider status reconciliation, chunk transfer, or a previous operator reconciliation.

The action reads the provider-acknowledged offset and persists that offset. It never sends upload chunks, retries a transfer request, marks an asset uploaded, or changes the asset lifecycle state. The creator completion endpoint remains responsible for independently verifying the stored object.

## Denied recovery conditions

| Condition | Operator policy |
| --- | --- |
| Session missing or malformed reference | No action; creator must inspect the original upload flow |
| Expired session | No action; creator must create a new upload session |
| No backend-owned resumable URI | No action; provider status cannot be verified |
| Session is verifying, uploaded, processing, ready, failed, rejected, or expired | No transfer recovery from Office |
| Failure stage is outside the transfer-provider stages | No action; use the owning lifecycle or processing workflow |

Firebase client-side fallback uploads do not expose a backend-owned provider session and therefore cannot be reconciled through this action.

## Audit and safety boundaries

Provider transfer failures and successful operator reconciliations remain append-only Control Plane audit events. Audit metadata is limited to session reference, fixed failure stage, exception class, acknowledged byte count, expected byte count, and provider completion indicator. Provider session URIs, response bodies, file names, object paths, raw exception text and credentials must never be stored or returned.

A successful status reconciliation is not evidence that the asset is uploaded, scanned, processed, ready, or published. No automatic retry, cancellation, deletion, or lifecycle transition is implemented by this policy.


## Operator action idempotency & audit trail

Every privileged provider-status reconciliation requires an `Idempotency-Key` request header. The backend stores only a SHA-256 digest of that key, a request fingerprint, the target session, the operator, and a sanitized response receipt. The uniqueness boundary is operator plus key digest. Reusing the same key and same operation returns the original HTTP result without contacting the provider again; reusing it for a different session is rejected and recorded as an audit conflict. The key itself is never persisted or returned.

The receipt and provider read occur in the same database transaction while the upload session is locked. A provider failure is also recorded as a completed receipt, so a network retry cannot repeat a failed provider call. A deliberate new attempt requires a new key. The UI retains the key after ambiguous network errors and discards it after a definitive HTTP response.

The Audit Explorer records the action ID, session ID, operator, action type, provider-acknowledged byte counts and result. Only principals with `audit.read` can view the bounded operator-action history on the Uploads tab. Raw provider details, idempotency key digests and request fingerprints are not exposed.


## Operator receipt retention

Completed operator-action receipts are idempotency records and response replay cache, not the permanent security audit ledger. The default retention is 90 days, configured with `CONTROL_PLANE_OPERATOR_ACTION_RETENTION_DAYS`. Only completed receipts older than the configured cutoff are eligible for cleanup; in-progress receipts are never selected. Cleanup is bounded to 1,000 receipts per run by default and supports a dry-run preview and an explicit maximum limit of 10,000.

Run `python manage.py cleanup_operator_action_receipts --dry-run` to preview and `python manage.py cleanup_operator_action_receipts` to execute. Schedule this command using the deployment's existing scheduler and an approved cadence; the repository does not define a production schedule. Receipt cleanup does not delete, update, or compact append-only `ControlPlaneAuditEvent` records. Audit retention remains separately configured and defaults to indefinite retention (`CONTROL_PLANE_AUDIT_RETENTION_DAYS=0`). After a receipt expires, an old idempotency key may no longer replay its historical response; the append-only audit event remains the durable record of the operator action.


## Operator action anomaly monitoring

The Uploads snapshot includes a read-only anomaly summary for principals with `audit.read`. It evaluates existing append-only audit events and operator-action receipts over rolling windows:

- At least 3 idempotency-key conflicts in 24 hours.
- At least 3 failed provider reconciliations in one hour.
- At least 10 operator actions by the same operator in one hour.

Alerts are aggregate-only: the summary does not expose operator IDs, email addresses, idempotency-key digests, request fingerprints, provider credentials or raw errors. The initial thresholds are operational heuristics and must be calibrated against production baselines before they are treated as risk scores. These signals do not establish fraud, account compromise or malicious intent. They do not block accounts, mutate upload sessions, retry transfers or change permissions. Review the underlying authorized Audit Explorer entries before taking action.
