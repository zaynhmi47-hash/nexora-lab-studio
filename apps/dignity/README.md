# Nexora Dignity

Dignity is Nexora's education and human-development product. Its Academic domain provides institution-scoped administration and authoritative academic records.

## Academic foundation

The Academic backend is organization-scoped and includes:
- course catalog and academic programs;
- curriculum course mapping and version lifecycle;
- course offerings, classrooms, terms and schedules;
- prerequisites and student KRS/study plans;
- gradebook, final grades and audit history.

## Graduation requirements and yudisium evidence

Institutions can configure cohort-specific mandatory requirements in addition to curriculum SKS and required-course checks. Supported requirement categories include thesis/final project, study-duration evidence, financial clearance, library clearance, laboratory clearance, administrative clearance, and other institution-defined checks.

API base: `/api/v1/organizations/{organization_id}/academic/`

- `GET/POST cohorts/{cohort_id}/graduation-requirements/`: list or configure a requirement (requires `academic.read` / `academic.manage`).
- `GET/POST memberships/{membership_id}/graduation-evidence/`: inspect the latest evidence state or submit a private evidence reference (requires `academic.manage`).
- `POST graduation-evidence/{evidence_id}/review/`: append a verified/rejected review version with reviewer and timestamp (requires `academic.manage`).
- `GET student/graduation-readiness/`: includes the mandatory institution checks and blockers alongside curriculum SKS.

Requirement definitions are cohort-scoped and organization-scoped. Evidence submissions and reviews are append-only versioned audit records; a review does not overwrite the submission. The readiness service considers only the latest evidence version and passes a mandatory requirement only when that version is verified. Rejected or pending evidence blocks readiness. The API stores a private evidence reference, not a public file URL; institutions must connect an authorized private storage workflow before storing actual files.

These checks are configurable institutional evidence gates, not automatic proof of thesis quality, study duration, or clearance. Integrations with finance, library, laboratory and thesis repositories are not included in this stage. A student becomes ready for institutional review only after all configured mandatory requirements and existing academic policy checks pass. Yudisium committee scheduling, minutes, quorum and formal decision remain a separate subsequent workflow.
