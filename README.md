# Nexora Monorepo

Unified monorepo for the Nexora ecosystem: products, shared packages, Nexora Core, infrastructure, documentation, and CI/CD.

## Architecture

**Modular Monolith → Service-Ready**

- `apps/` — product applications
- `services/nexora-api/` — Django Nexora Core
- `services/workers/` — asynchronous/background workloads
- `packages/` — shared frontend/platform packages
- `infrastructure/` — Firebase and Google Cloud configuration
- `tooling/` — repository-wide development tooling
- `docs/` — architecture and product documentation

## Products

Nexora Office, Nexora Business, Nexverse, Dignity, Nexora Finance, Nexora Launch, Nexora News, Nexora Education, Nexora Social, and Nexora Studio.

## Principles

1. Shared foundation, independent products.
2. Domain boundaries before microservices.
3. Nexora UUID is the internal identity anchor.
4. Firebase integrations stay behind provider-neutral ports/adapters.
5. No secrets are committed to Git.
6. Every product remains independently deployable.

## Development

See `docs/architecture/` and `CONTRIBUTING.md` for the initial conventions. Product implementations are added incrementally; this commit establishes the repository foundation only.

## Day-Date Date Planner

The Date Planner supports match-scoped invitations, partner acceptance or decline, lifecycle updates, partner-approved rescheduling, versioned reminders for both participants, and optional device-calendar synchronization in the mobile app. The API and mobile implementation are covered by the dedicated `.github/workflows/day-date-ci.yml` workflow. Date reminders are processed by `run_date_plan_reminders`; Expo push deliveries are persisted in `DatingPushDeliveryOutbox` and retried by `run_dating_push_outbox`. Both management commands must be scheduled by the deployment environment. Push delivery is at-least-once: a worker crash after provider acceptance but before recording success can cause a duplicate provider delivery, because Expo does not provide an idempotency key for this flow. The push outbox worker rechecks the recipient's current push preferences, match/block state, conversation state, and date-plan eligibility immediately before contacting Expo; jobs that are no longer eligible are cancelled rather than retried. The mobile API contract and notification settings screen expose the date-plan push preference; failed preference updates restore the last server-confirmed settings. The settings screen also provides retry actions for preference-load and save failures, accessible switch roles, labels and checked/disabled state, stable test IDs for notification controls, and explicit save feedback. Backend regression coverage verifies that queued Date Planner pushes are cancelled when category consent is revoked before delivery, message pushes are suppressed while the recipient is actively viewing the conversation or has blocked the match, and stale presence older than 60 seconds no longer suppresses a message push. The mobile planner also clears a selected match when a successful match refresh shows that the match is no longer active. Date Planner invitation controls expose accessible accept/decline labels, busy/disabled state, and stable per-plan test IDs; the send-invitation action has an accessible busy state and a stable test ID. Reschedule approval/rejection, opening and submitting a reschedule proposal, cancellation, and completion controls also expose accessible labels, busy/disabled state where applicable, and stable test IDs. Completing or cancelling a date removes its linked device-calendar event; if local cleanup fails, the app tells the user to remove the event manually. Backend regression coverage also verifies that a queued reminder push is cancelled if its accepted date plan is cancelled before delivery.

Calendar event creation also validates that the accepted plan has a non-empty title, valid IANA timezone, valid start timestamp, and a non-empty meeting location before creating or updating a device event. This prevents incomplete API data from producing unusable calendar entries.

Device-calendar synchronization rolls back a newly created event when SecureStore cannot persist its event ID. If the calendar provider also refuses rollback, the app surfaces the orphan event ID so the user can remove it manually rather than silently leaving an untracked duplicate. Date Planner push delivery also rechecks that the plan remains accepted; queued reminders for cancelled or completed plans are cancelled before provider delivery.
