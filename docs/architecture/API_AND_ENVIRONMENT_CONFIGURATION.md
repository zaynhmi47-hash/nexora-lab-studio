# Backend and API configuration

This document is the operator-facing reference for the Nexora API environment.

## Django environment

Copy `.env.example` to `.env` inside `services/nexora-api/` for local development.
Never commit the real `.env` file.

| Variable | Purpose | Notes |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | Selects the settings profile | Use `config.settings.development`, `config.settings.testing`, or `config.settings.production`. |
| `SECRET_KEY` | Django signing key | Use a unique secret outside source control. |
| `DEBUG` | Enables development diagnostics | Must be false in production. |
| `ALLOWED_HOSTS` | Allowed HTTP hostnames | Comma-separated list. |
| `CSRF_TRUSTED_ORIGINS` | Trusted browser origins for CSRF | Include scheme, host, and optional port. |
| `CORS_ALLOWED_ORIGINS` | Browser origins allowed to call the API | Exact origins only; do not use a wildcard with credentials. |
| `DATABASE_URL` | Django database connection | SQLite is for local development; use PostgreSQL for deployed environments. |
| `DATABASE_CONN_MAX_AGE` | Database connection reuse | Tune for the deployment runtime. |
| `DATABASE_CONN_HEALTH_CHECKS` | Validate reused database connections | Recommended true. |

## Firebase Admin environment

Firebase Admin credentials are server-only. Never prefix these variables with
`EXPO_PUBLIC_`, expose service-account JSON to a mobile app, or commit the
credential file.

| Variable | Purpose |
| --- | --- |
| `FIREBASE_PROJECT_ID` | Firebase project identifier |
| `FIREBASE_STORAGE_BUCKET` | Default object storage bucket |
| `FIREBASE_DATABASE_URL` | Realtime Database URL, when used |
| `FIREBASE_CREDENTIALS_FILE` | Absolute path to a private service-account JSON; blank uses Application Default Credentials |

Firebase initialization is lazy. A feature that does not use Firebase should
not require Firebase credentials merely to import Django settings or start
unrelated domain services.

## Expo client environment

Expo public variables are configuration, not secrets. The mobile app may
contain Firebase web/client configuration and the public Nexora API base URL.
It must never contain Firebase Admin credentials, private keys, or database
service-account material.

Set `EXPO_PUBLIC_NEXORA_API_URL` to a URL reachable from the device:

- Android emulator: use the host bridge address configured by the local setup.
- Physical Android device: use the development machine's LAN address and ensure
  both devices share a reachable network.
- Expo Web: use the browser-reachable API origin.
- Codespaces: use the forwarded HTTPS URL for the API port.

Do not rely on `localhost` as a universal default: on a physical device it
points to the device itself.

## API route ownership

The version root is `/api/v1/`. Route composition lives in
`services/nexora-api/api/v1/urls.py`; domain groups are split into
`urls_platform.py`, `urls_health.py`, `urls_learning.py`,
`urls_islamic.py`, `urls_platform_domains.py`, `urls_social.py`, and
`urls_finance.py`.

Add endpoints to the route module owned by the domain. Keep individual view
imports out of the central version registry. Existing URL paths should remain
stable unless an explicit API deprecation plan is approved.

## Local validation

From `services/nexora-api/`:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
pytest tests/test_api_route_registry.py -q
```
