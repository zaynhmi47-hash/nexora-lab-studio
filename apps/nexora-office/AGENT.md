# Nexora Office — AGENT.md

## Mission
Nexora Office is the private internal administration and operations application for Nexora owners and authorized employees. It is not a public coworking product and it is not the end-user document editor suite.

The application provides a secure control surface for monitoring connected Nexora products, operational health, application registry, access governance, security events and audit activity.

## Product boundaries
- Overview: ecosystem status, connected applications, service health and operational alerts.
- Application registry: registered Nexora products, environments, integration state and ownership metadata.
- Operations: API/service diagnostics, availability and controlled operational actions.
- Identity and access: authorized operator accounts, roles and permission visibility.
- Security: authentication/security events, access reviews and incident visibility.
- Audit: searchable, immutable administrative activity with actor, action, target, timestamp and outcome.
- Settings: safe operational preferences and configuration metadata; secrets remain server-side.

## Technology
- Mobile frontend: Expo + React Native + Expo Router + TypeScript.
- Backend: Django + Django REST Framework in services/nexora-api.
- Identity: Firebase Authentication for external identity verification; internal Nexora UUID is canonical.
- Persistence: PostgreSQL through Django models.
- Firebase services are provider integrations, not a replacement for relational authorization, audit or registry data.

## Architecture and security
- The mobile app is an API client only. It must not connect directly to privileged Firestore collections or use Firebase Admin credentials.
- Every privileged request sends a Firebase ID token as a Bearer token. Django verifies it and resolves the internal Nexora identity.
- A valid Nexora identity alone does not grant Office access. The backend must require an enabled ControlPlanePrincipal and the permission for the requested action.
- Never trust client-supplied role, permission, user ID or organization ID.
- Do not expose tokens, secrets, raw credentials, request bodies or private configuration in dashboard responses or logs.
- Control Plane's existing /ops/ browser interface remains a development-only surface; it is not the production mobile API.
- Core owns shared identity, organizations, authorization primitives, files and notifications. Office owns its internal operator experience and product-specific registry/operations workflows.
- Keep Firebase SDK types and provider details behind the backend infrastructure boundary.

## Frontend ownership
The mobile frontend owns navigation, operator workflows, responsive layouts, loading/empty/error states and API consumption. Use Expo Router route groups and feature modules. Keep screens thin and move API/auth/theme logic into lib and feature modules. Never use permanent mock data to simulate backend functionality.

## Backend ownership
The Django backend owns operator authorization, application registry, service diagnostics, audit events, security workflows, persistence and privileged actions. Use DRF serializers/services where business logic grows. Add permission-negative tests for every privileged endpoint.

## Definition of done
Every feature must define the required ControlPlanePermission, response contract, failure behavior, audit requirements and tests. Never expose privileged operations through client-only checks.