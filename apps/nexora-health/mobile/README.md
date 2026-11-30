# Nexora Health Mobile

Expo Router mobile client for Nexora Health. It consumes the versioned Health API in `services/nexora-api` and must reuse the canonical Nexora identity session.

## Configuration
- `EXPO_PUBLIC_NEXORA_API_URL`: API origin, without the `/api/v1` suffix.
- Call `configureHealthSession(async () => accessToken)` from the shared Nexora authentication integration before requesting protected data.
- Never put Firebase Admin credentials, private keys or user tokens in Expo public environment variables.

The auth provider is intentionally not implemented locally: Nexora Health must not create a parallel identity or login system.

## Commands
Run from repository root:
```bash
pnpm --filter nexora-health-mobile typecheck
pnpm --filter nexora-health-mobile start
```

## Current screens
- Dashboard: profile creation and authorized profile listing.
- Vital monitoring: manual measurements and history.
- Medical records: patient-reported notes, event dates, provenance, private PDF/JPEG/PNG uploads, scan status and server-mediated access.
- Medication: medication list, dosage/schedule metadata, pause/resume, taken/skipped dose logs and dose history.

Medical attachment scan states refresh automatically every 8 seconds while the record panel is open. Medical attachments remain inaccessible until the deployed ClamAV worker records a clean scan. Users can delete an attachment; it is hidden immediately while private object deletion is completed or retried by the backend purge worker. Scanner/storage outages use exponential retry scheduling. Medication schedules are persisted as profile data. Push/local notifications and timezone-aware reminder delivery are not implemented yet.
