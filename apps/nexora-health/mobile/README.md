# Nexora Health Mobile

Expo Router mobile client for Nexora Health. This app consumes the versioned Health API in `services/nexora-api` and must reuse the canonical Nexora identity session.

## Configuration
- `EXPO_PUBLIC_NEXORA_API_URL`: API origin, without the `/api/v1` suffix.
- Call `configureHealthSession(async () => accessToken)` from the shared Nexora authentication integration before requesting protected data.
- Never put Firebase Admin credentials, private keys or user tokens in Expo public environment variables.

The auth provider is intentionally not implemented locally: Nexora Health must not create a parallel identity or login system.

## Commands
Run from the repository root:
```bash
pnpm --filter nexora-health-mobile typecheck
pnpm --filter nexora-health-mobile start
```

## Current screen
The initial dashboard loads authorized Health profiles and presents loading, empty, error and retry states. Medical records, vitals, medication and lifestyle modules remain staged until their API contracts and user workflows are ready.
