# Nexora Identity — Birth Date Governance

Birth date is a central account attribute. Dating applications may collect the
initial value during their onboarding flow, but may not silently replace an
existing value.

## Data ownership

- `NexoraUser.birth_date` is the canonical account value.
- `birth_date_source` records whether the value came from initial self-declaration,
  a legacy migration, or an approved correction.
- `birth_date_recorded_at` records when the current value was recorded.
- `birth_date_verified_at` is set only after an approved correction review.
- The migration copies existing DatingProfile birth dates into NexoraUser and
  leaves their verification timestamp empty. Legacy data is not represented as
  verified evidence.
- Day-Date retains its profile birth_date as a compatibility mirror for existing
  age filtering. The onboarding write and correction approval update both
  values in one transaction.

## Self-service API

- `GET /api/v1/identity/birth-date/` returns only the authenticated user's date,
  source, verification state, and pending correction metadata.
- `POST /api/v1/identity/birth-date/` submits a correction request. It requires
  recent Firebase reauthentication (auth_time within ten minutes), a different
  valid date, and a reason of at least 20 characters.
- Only one pending correction per account is permitted.
- A request does not change the canonical date.

## Internal review API

- `GET /ops/identity/birth-date-corrections/` lists up to 100 pending requests.
- `POST /ops/identity/birth-date-corrections/{request_id}/` accepts
  `decision=approve|reject` and a review note of 10–1000 characters.
- Review requires the Control Plane `security.manage` permission.
- A reviewer cannot review their own request.
- Approval updates the canonical identity date, marks the correction verified,
  updates the Day-Date compatibility mirror, and records reviewer, decision,
  note, and timestamp on the request.
- A stale request is rejected if the account date changed after submission.

Birth dates are sensitive identity data. The API does not include the full date
in general session payloads or expose it to other users. A separate verification
evidence upload/review process is not yet implemented; the current approval
process is an internal security-admin decision and must not be described as
automated document verification.


The internal Control Plane dashboard includes a security-admin review queue.
Reviewers with security.manage can approve or reject requests with a mandatory
review note. The dashboard does not accept identity-document uploads; any
supporting evidence must be checked through the approved internal process and
must not be stored in ordinary request notes.

Every approve/reject decision also writes an immutable Control Plane audit event
with the request ID, decision, reviewer, and target account. Exact birth dates
are deliberately omitted from audit metadata.

## Audit trail

Correction submission and review actions are written to the append-only Control
Plane audit stream. Audit metadata contains only the correction request UUID and
decision state; it deliberately excludes current/requested birth dates, free-text
reasons, evidence, and credentials. The review record itself retains the
reviewer, decision, note, and timestamp. The Control Plane dashboard provides the
security-admin review queue and refreshes the audit timeline after a decision.

A security-admin decision is a **manual review**, not identity-document verification.
Approved corrections are marked `reviewed_correction`; the
`birth_date_verified_at` field remains empty until a future trusted verification
provider or documented evidence workflow actually verifies the date. If a
correction changes the account age below 18, Day-Date Discovery visibility is
automatically disabled. The review queue currently captures a reason and
reviewer note only; it does not collect or validate identity documents.

The owner status endpoint also returns the latest correction outcome (pending,
approved, rejected, or cancelled) without exposing reviewer identity or internal
review notes. Day-Date polls only while a request is pending and refreshes profile,
Discovery, Matches, and conversation-inbox caches when the canonical date changes.

If a reviewed correction establishes that the account is under 18, the approval
transaction also disables Day-Date discovery, deactivates active matches and
conversations, cancels pending date plans and reminders, clears associated presence records, and schedules realtime
access-revocation events after commit. Day-Date REST and WebSocket checks enforce
the same adult gate. Nexora Identity status and correction endpoints remain
available to the account owner.

Initial Day-Date onboarding stores an accurate past birth date even when it
indicates an under-18 account. In that case the dating profile mirror is created
with Discovery disabled; dating REST and realtime access are blocked, while the
account owner can still read their own profile and use Identity status/correction
endpoints. This avoids rejecting an accurate date and accidentally encouraging
users to enter a false adult date.
