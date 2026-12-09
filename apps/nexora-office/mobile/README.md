# Nexora Office Mobile

Internal Nexora owner/employee operations app. Built with Expo, React Native, Expo Router and TypeScript.

## Setup

1. Copy `.env.example` to `.env`.
2. Set `EXPO_PUBLIC_NEXORA_API_URL` to the reachable Django API base URL.
3. Set Firebase web-app configuration values for the Firebase project used by Nexora Authentication.
4. Install dependencies from the monorepo root with `pnpm install`.
5. Run `pnpm --filter @nexora/nexora-office-mobile start`.

For a physical device, do not use `localhost` for the API URL. Use the development machine's reachable LAN address or a secure development tunnel.

## Quality checks

Run `pnpm --filter @nexora/nexora-office-mobile typecheck` from the monorepo root after changing screens or API contracts.

## Security

The app obtains Firebase ID tokens through Firebase Authentication and sends them to Django as Bearer tokens. It does not contain Firebase Admin credentials or direct privileged database access. Django remains authoritative for ControlPlanePrincipal status and permissions.

## Initial implementation scope

- Firebase email/password sign-in foundation.
- Authenticated Django API client.
- Operations overview and application registry read views.
- Operator account and sign-out.
- Owner-only operator inventory, role changes and account enable/disable controls.
- Read-only Security Center backed by existing Nexora Identity login events and device registry.
- Paginated Audit Explorer for Control Plane events, with event type, outcome, actor and target filters; metadata is reduced through a server-side allowlist.
- Read-only Operations Monitoring and Alert Center with database/Firebase-configuration/API-inventory checks and 24-hour failed-audit alerts.
- Cross-account security data requires the Control Plane `security.read` permission; responses are no-store and omit raw device fingerprints, auth claims, IP addresses and inferred locations.
- Session revocation remains a separate follow-up workflow; the Audit Explorer requires `audit.read`, and Operations Monitoring requires `services.read`.

## Ecosystem Integration Monitoring

- Read-only `GET /api/v1/control-center/integrations/` uses the canonical application registry and Django route inventory; it does not create a second registry.
- The mobile Integrations tab shows route registration per registered application and Firebase configuration state.
- Route registration is evidence that a Django URL is mounted, not proof of application uptime or successful end-to-end requests. Firebase is checked for configuration only.
- Cross-application sync failures are explicitly marked not instrumented because no central sync-job ledger is currently available. Do not interpret this as zero failures.
- Access uses the existing `services.read` permission. Responses are no-store and no credentials or provider secrets are exposed.