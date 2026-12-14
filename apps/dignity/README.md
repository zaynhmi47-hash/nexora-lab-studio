# Nexora Dignity

Dignity is Nexora's education and human-development product. Its Academic domain provides institution-scoped administration and authoritative academic records.

## Academic foundation

The Academic backend is organization-scoped and includes:
- course catalog and academic programs;
- curriculum course mapping and version lifecycle;
- course offerings, classrooms, terms and schedules;
- prerequisites and student KRS/study plans;
- gradebook, final grades and audit history.

## Curriculum version lifecycle

API base: `/api/v1/organizations/{organization_id}/academic/`

- `GET/POST curriculum-versions/`: list versions or create a draft.
- `GET/POST curriculum-versions/{version_id}/courses/`: inspect or add course mappings.
- `PATCH/DELETE curriculum-versions/{version_id}/courses/{entry_id}/`: update or remove draft mappings.
- `POST curriculum-versions/{version_id}/publish/`: publish a non-empty draft.
- `POST curriculum-versions/{version_id}/retire/`: retire a published version.

A version is created as a draft. Publishing requires at least one active course mapping and records publisher/time provenance. Published and retired version metadata and course mappings are immutable. Catalog courses referenced by published/retired curricula cannot be edited or archived. Lifecycle and mapping changes are written to the Control Plane audit log.

The mobile Academic workspace supports program selection, draft creation, course mapping, publication and retirement. Official records remain institution-authoritative; learning activity does not silently become official grades or attendance.

## Verification

Backend CI checks Django system configuration, migration consistency, the Academic test suite and API guardrails. Dignity mobile typecheck is included in Frontend CI.

## Curriculum review and validation

Before a draft can be published, the mobile workspace can request a validation report:
- total course count and credit units;
- required/elective course and credit totals;
- credit distribution by recommended semester;
- warnings for missing effective dates, missing required/elective groups, and gaps between mapped semesters.

An empty curriculum is a blocking error. Other findings are review warnings rather than universal accreditation rules; institutions remain responsible for applying their own program-specific minimum/maximum credit and accreditation requirements. The publish action is enabled only after a current validation report confirms the selected draft is publishable.

API: `GET /curriculum-versions/{version_id}/validation/` (requires `academic.read`).

## Student cohort and curriculum binding

An academic cohort binds one organization program and admission year to exactly one published curriculum version. The API rejects draft, retired, cross-organization, cross-program, and out-of-effective-period curriculum versions. A unique constraint prevents duplicate cohorts for the same program and admission year.

API: `GET/POST /cohorts/` under the Academic organization scope. Cohorts can be attached to classrooms; existing classrooms remain compatible because the cohort relation is nullable during migration.

For cohort-bound classrooms, KRS only accepts an open course offering whose active curriculum mapping belongs to the cohort's exact published curriculum version and program. Legacy classrooms without a cohort retain their existing enrollment and KRS behavior. The cohort's curriculum assignment is immutable through the current API; changing a cohort to another curriculum requires a separately audited migration workflow rather than an in-place edit.

## Student graduation progress

API: `GET /api/v1/organizations/{organization_id}/academic/student/progress/` (requires an authenticated active organization member with `academic.read`). The endpoint resolves the student's active cohort from active student classroom enrollments and requires exactly one active cohort. It reads the cohort's published curriculum mapping and counts only `AcademicCourseCompletion` records with `verified` status. Pending or rejected evidence is not counted.

The response reports total/completed/remaining curriculum SKS, completion percentage, required and elective credit totals, and per-course completion state. This is an academic progress view, not a final graduation decision or diploma eligibility determination. The institution remains responsible for final checks such as GPA, residency, thesis, administrative clearance and other locally configured requirements.

The Dignity mobile Progress tab displays this organization-authoritative summary. Learning activity and illustrative journey metrics are not converted into official course completion.

## Student transcript and course attempts

API: `GET /api/v1/organizations/{organization_id}/academic/student/transcript/` (requires an authenticated active organization member with `academic.read`). The endpoint returns only the authenticated student's published final-grade records. Each record includes course, term, credit units, attempt number, final score, outcome, publication provenance and immutable grade-revision history.

Attempt numbers are ordered per course by academic term. Grade revisions remain visible so corrections do not erase the original score history. The transcript includes a GPA only when the program has a configured, complete score-to-grade-point scale. If no scale exists, the response explicitly reports why GPA is unavailable; no default conversion is assumed.

## Configurable grade scale and GPA

Institutions configure a versioned grade scale per academic program:

- `GET/PUT programs/{program_id}/grade-scale/` (requires `academic.read` / `academic.manage`).
- Each scale defines its numeric score range and bands, grade letter, grade-point value, and pass indicator.
- Bands must cover the complete score range without overlaps. Each update creates a new version and deactivates the previous version; existing grade records are not rewritten.
- Repeat-course treatment must be selected explicitly: `latest`, `highest`, or `all`. The system never silently chooses a repeat policy.
- GPA is the SKS-weighted mean of grade points, calculated only from published final grades for one program. Missing or out-of-range mappings make GPA unavailable rather than producing a partial result.

The mobile Transcript tab displays the calculated GPA, credit total, active scale version and repeat policy. It also displays an IP semester summary for each academic term with published grades, calculated independently from the cumulative GPA. Both calculations use the configured repeat-attempt policy and only published final grades; missing scales or unmapped scores remain explicitly unavailable. When the transcript spans multiple study programs, the service does not invent a combined IPK or semester index. The institution remains responsible for approving the scale and its academic regulations.

## Graduation readiness (preliminary)

API: `GET /api/v1/organizations/{organization_id}/academic/student/graduation-readiness/` (requires authenticated active organization membership and `academic.read`). The endpoint resolves exactly one active student cohort, reads the cohort's published curriculum, and counts only verified course-completion evidence.

Institutions configure `AcademicGraduationPolicy` per cohort in Django Admin. Current configurable checks are minimum total SKS, minimum elective SKS, and whether every required curriculum course must be verified. Missing policy is explicitly reported as `policy_not_configured`; the system does not silently apply a generic national threshold.

A positive result means `ready_for_institutional_review`, not graduated or eligible for yudisium. Thesis/final-project verification, study-duration rules, financial/library clearance, and institution-specific documents are not yet integrated and are explicitly disclosed in the response. The mobile Graduation tab displays the checks, blockers, and outstanding required courses.


## Official academic documents and public verification

The official transcript issuance workflow snapshots the student's published transcript at the moment of issuance. Each issued document receives an organization-scoped serial number, a high-entropy public verification token, an issuer and timestamp, and a SHA-256 hash of the canonical snapshot. The snapshot and issuance provenance are immutable; documents are retained as audit records and cannot be deleted. Revocation records the actor, timestamp and mandatory reason, and cannot be reversed.

- `GET /api/v1/organizations/{organization_id}/academic/student/documents/`: list the authenticated student's issued documents.
- `POST /api/v1/organizations/{organization_id}/academic/student/documents/issue/`: institution staff with `academic.manage` issues a transcript for an active organization membership by sending `membership_id`. Issuance is rejected when no published final-grade records exist.
- `GET /api/v1/organizations/{organization_id}/academic/student/documents/{document_id}/download/`: owner-only PDF download. The PDF includes a QR code and verification URL.
- `POST /api/v1/organizations/{organization_id}/academic/documents/{document_id}/revoke/`: institution staff with `academic.manage` revokes a document with a required reason.
- `GET /api/v1/academic/documents/verify/{token}/`: public verification returns only document type, serial number, institution, issue date, integrity state and validity. It does not expose student identity, grades, transcript rows, or the snapshot hash.

The PDF is a rendering of the immutable issuance snapshot, not a live transcript query. Verification recalculates the SHA-256 digest and reports integrity failure if the stored snapshot changes. Public verification is not a qualified electronic signature or a substitute for institution-specific legal signing requirements; the issuing institution remains responsible for issuer authority and applicable regulations.


## Institutional graduation decisions and additional academic documents

The preliminary readiness endpoint does not itself confer graduation. An authorized institutional officer records a separate, versioned, immutable decision after reviewing the current readiness report:

- `POST /api/v1/organizations/{organization_id}/academic/memberships/{membership_id}/graduation-decisions/` (requires `academic.manage`).
- `GET` on the same route returns the decision history, including decision version, reference number, rationale, officer and date.
- An approval is rejected unless the current configured readiness checks return `ready_for_institutional_review`. Every decision stores the readiness snapshot and institutional reference number. Later decisions append a new version rather than overwriting the previous decision.

The official document issuer now supports three document types through `POST /api/v1/organizations/{organization_id}/academic/student/documents/issue/` with `membership_id` and `document_type`:

- `transcript`: snapshot of published final grades.
- `graduation_certificate`: an institutional graduation certificate; requires the latest decision to be approved and current readiness to remain eligible.
- `student_status_letter`: requires an active student academic enrollment and snapshots the active program/cohort/term context.

All types use immutable snapshots, organization-scoped serial numbers, issuer/time provenance, SHA-256 integrity checks and QR verification. Public verification remains limited to document type, serial number, institution, issue date, status and integrity result. Student identity, grades and the snapshot are not exposed publicly.

Important scope boundary: the graduation certificate is an institutional document backed by the institution's recorded decision. It is not represented as a state-issued diploma or a qualified electronic signature. The readiness policy currently covers configured curriculum SKS and required-course checks only; institutions must complete thesis, duration, administrative, regulatory and other applicable checks before recording an official graduation decision or issuing a credential that has legal diploma status.

## Graduation requirements and yudisium evidence

Institutions can configure cohort-specific mandatory requirements in addition to curriculum SKS and required-course checks. Supported requirement categories include thesis/final project, study-duration evidence, financial clearance, library clearance, laboratory clearance, administrative clearance, and other local requirements.

API base: `/api/v1/organizations/{organization_id}/academic/`

- `GET/POST cohorts/{cohort_id}/graduation-requirements/`: list or configure a requirement (requires `academic.read` / `academic.manage`).
- `GET/POST memberships/{membership_id}/graduation-evidence/`: staff-only inspection and legacy reference submission (requires `academic.manage`).
- `GET/POST student/graduation-evidence/`: authenticated student reads cohort requirements and submits their own PDF/JPG/PNG evidence (requires `academic.read`). Uploads are limited to 15 MB and stored in the private Firebase Storage namespace `academic-graduation-evidence`; the API validates the MIME type, filename extension and file signature.
- `GET student/graduation-evidence/{evidence_id}/download/`: owner-only download for the authenticated student (requires `academic.read`).
- `GET student/graduation-evidence/{evidence_id}/access/` and `GET graduation-evidence/{evidence_id}/access/`: owner/staff-authorized short-lived signed URL (2 minutes); do not persist or share the URL.
- `GET graduation-evidence/{evidence_id}/download/`: staff-only download (requires `academic.manage`).
- `GET cohorts/{cohort_id}/graduation-evidence-dashboard/`: staff dashboard data grouped by active student, requirement, and latest evidence version (requires `academic.manage`).
- `POST graduation-evidence/{evidence_id}/review/`: append a verified/rejected review version with reviewer and timestamp (requires `academic.manage`).
- `GET student/graduation-readiness/`: includes mandatory institutional checks and blockers alongside curriculum SKS.

Requirement definitions are cohort-scoped and organization-scoped. Evidence submissions and reviews are append-only versioned audit records; a review does not overwrite the submission. Review versions preserve the original private object reference and file metadata. Readiness considers only the latest evidence version and passes a mandatory requirement only when that version is verified. Rejected or pending evidence blocks readiness. Uploaded objects are never made public and are downloaded through an authenticated API after tenant and owner/staff authorization. Firebase Storage must be configured with `FIREBASE_PROJECT_ID` and `FIREBASE_STORAGE_BUCKET` (plus the service credential configuration used by the API) before uploads can succeed.

These checks are configurable institutional evidence gates, not automatic proof of thesis quality, study duration, or clearance. Integrations with finance, library, laboratory and thesis repositories are not included in this stage. Institutions must configure requirements and verify evidence. Committee scheduling, minutes and quorum remain a separate workflow. The formal graduation decision endpoint checks the readiness service and requires a completed yudisium session for the same cohort, including the recorded chair attendance, quorum, and minutes. The issued graduation certificate snapshot preserves the yudisium session provenance.


## Yudisium session and committee workflow

The staff yudisium workspace manages an institution-scoped session for an academic cohort.

- `GET/POST cohorts/{cohort_id}/yudisium-sessions/`: list or schedule a cohort yudisium session.
- `GET/PATCH yudisium-sessions/{session_id}/`: inspect the session, update its schedule and minutes, or complete/cancel it.
- `GET/POST yudisium-sessions/{session_id}/committee/`: inspect or assign active organization members as chair, secretary, or committee members.
- `PATCH yudisium-sessions/{session_id}/committee/{committee_member_id}/attendance/`: record present/absent attendance.

The workflow requires `academic.manage`. Committee membership is constrained to active memberships in the same organization. A session cannot be completed unless the configured quorum is present, the chair is present, and minutes are recorded. Completed and cancelled sessions are locked against further workflow changes. Session, roster, attendance, and completion changes are written to the Control Plane audit log.

API: `POST memberships/{membership_id}/graduation-decisions/` records the institution's decision. For `decision=approved`, the request must include `yudisium_session_id` referencing a completed session for the student's cohort; rejected decisions may be recorded without a completed session. The decision history returns the linked session reference.

The mobile Yudisium tab is an operations interface. It does not itself issue a graduation decision or certificate. An approved institutional graduation decision now requires a completed yudisium session for the same cohort, with recorded chair attendance, quorum, and minutes, in addition to passing every configured readiness check. The decision stores the session reference, and the graduation certificate snapshot carries the session provenance. Rejected decisions remain available to record institutional deferrals or holds. Candidate-by-candidate agenda, signed attendance, committee voting, and formal electronic signatures remain future extensions.


## Student evidence submission and staff review

- Students view active cohort requirements at `student/graduation-evidence/` and submit evidence as multipart form data with `requirement_id`, `file`, and optional `submission_note`.
- Private evidence accepts PDF, JPG, and PNG up to 15 MB. The backend checks the declared MIME type, filename extension, and file signature before storing it in Firebase Storage under an organization/member/requirement-scoped object reference.
- Students can inspect only their own submissions. Staff with `academic.manage` can inspect the cohort dashboard, open private files through short-lived access references, and approve or reject the latest pending evidence.
- Evidence and review history are append-only versions. A rejected submission can be resubmitted as a new version; pending or verified evidence cannot be replaced.
- Storage failures return HTTP 503. Evidence file access is never exposed as a permanent public URL.
- The mobile Graduation tab supports student submission and status tracking. The mobile Yudisium tab includes the staff evidence review dashboard and review actions.


## Identity and organization membership integration

Dignity mobile resolves the signed-in Firebase session through the Nexora Identity API and loads only organizations returned by the authenticated organization-list endpoint. Selecting an organization is a local navigation choice; it does not grant access or manufacture an active membership.

The mobile Organization Provider verifies the selected organization against `GET /api/v1/organizations/{organization_id}/membership/`. The returned membership ID, organization ID, role and status are server-authoritative. Academic screens should require a successfully verified active membership before treating the selected organization as an authorized workspace. A failed or suspended membership check must remain an access-denied state, not fall back to a local active status.

The backend organization endpoints use Firebase token verification, internal Nexora identity resolution and active membership filtering. Cross-organization membership lookups and suspended memberships are denied. Backend regression tests cover these cases. The web client still uses its demo authentication and mock-user storage; replacing that flow with the same Firebase/Nexora Identity contract remains outstanding and is tracked as the next web integration task.


## Web authentication safety boundary

The Dignity web demo authentication is explicitly development-only. Demo accounts, in-memory registration, simulated password-reset success, and serialized demo sessions are rejected or cleared in production builds. A user object in browser local storage is not accepted as proof of identity. This intentionally fails closed until the web client is connected to Firebase Authentication and the Nexora Identity API.

Production web sign-in, registration, password reset, token-backed API requests, server-side identity resolution, organization membership verification, and role-based route protection are not yet available. Do not deploy the web client as an authenticated production application until that integration is complete. Mobile Firebase/Nexora Identity integration remains the currently available authenticated client path.


## Dignity Web Firebase Authentication and Nexora Identity

The web client now has a Firebase Authentication adapter that:
- restores the Firebase session through the ID-token change listener;
- supports email/password sign-in, account creation, password reset, and sign-out;
- exchanges the Firebase ID token for the canonical internal identity through `GET /api/v1/identity/session/`;
- rejects a session when Nexora Identity cannot verify or resolve it;
- uses the internal Nexora UUID as the application user ID and does not accept a browser-selected role.

Configure the public Firebase Web app values and the API base URL in `apps/dignity/web/.env` using `.env.example` as a template. The required variables are `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID`, and `VITE_NEXORA_API_BASE_URL`; the auth domain, storage bucket and messaging sender ID should also be populated from the Firebase Web app configuration. These are public client configuration values, not Firebase Admin credentials. Never put a service-account key in a Vite environment variable.

Demo accounts, guest access, mock OAuth controls and the Auth Developer HUD are development-only. Production sessions are restored from Firebase; browser-stored demo user objects are not accepted as identity. The frontend currently assigns the least-privileged learner presentation role; organization-level permissions must be resolved from the backend membership API and must not be inferred from Firebase profile data.

The web Organization Provider calls `GET /api/v1/organizations/` and `GET /api/v1/organizations/{organization_id}/membership/` with a fresh Firebase ID token. It clears organization state when the identity changes or signs out, ignores stale requests, and accepts a membership only when the returned organization ID matches the selected organization and the server reports `status=active`. Suspended, revoked, missing, and failed membership checks remain denied states. The workspace bar displays the selected institution and verification result. Production navigation role is derived from the verified membership role; local role switching remains development-only. Backend permissions remain authoritative for every protected API request.

Remaining integration boundary: Dignity Web's course, learning, community, AI Tutor, portfolio, and academic feature services still contain mock/demo data and have not yet been migrated to authenticated API contracts. There are not yet dedicated academic route guards in the current web route model; the organization context and membership foundation are in place for that next migration. Do not treat a Firebase-authenticated identity as automatic membership in an institution.
