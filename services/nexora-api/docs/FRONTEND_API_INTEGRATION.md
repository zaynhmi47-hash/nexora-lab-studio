# Frontend API integration (Expo Router)

## 1. Configure the API origin

Set the backend origin in each app's local environment file. Do not commit real
production secrets.

```env
EXPO_PUBLIC_API_URL=https://your-api-domain.example/api/v1
```

For local development, use the Codespaces forwarded HTTPS URL or the computer's
LAN address. `localhost` inside a physical phone points to the phone itself.

## 2. Create a small typed client

Keep the API origin and transport in one module (for example,
`lib/api/client.ts`). The token callback must return the credential expected by
the endpoint being called. Identity endpoints may use a Firebase ID token while
other Nexora endpoints may use the configured Nexora identity credential.

```ts
export type TokenProvider = () => Promise<string | null>;

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly payload: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function createApiClient(
  baseUrl: string,
  getToken: TokenProvider,
) {
  const origin = baseUrl.replace(/\\/+$/, "");

  return async function apiRequest<T>(
    path: string,
    init: RequestInit = {},
  ): Promise<T> {
    const token = await getToken();
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");

    if (init.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (token) headers.set("Authorization", `Bearer ${token}`);

    const response = await fetch(
      `${origin}/${path.replace(/^\\/+/, "")}`,
      { ...init, headers },
    );

    const contentType = response.headers.get("content-type") ?? "";
    const payload = contentType.includes("application/json")
      ? await response.json()
      : await response.text();

    if (!response.ok) {
      const message =
        typeof payload === "object" && payload !== null && "detail" in payload
          ? String((payload as { detail: unknown }).detail)
          : `API request failed (${response.status})`;
      throw new ApiError(message, response.status, payload);
    }

    return payload as T;
  };
}
```

## 3. Connect the identity provider

Pass the token getter from the app's existing auth adapter. Do not create a
second login flow in the API client.

```ts
import { createApiClient } from "./client";
import { auth } from "@/lib/firebase";

export const api = createApiClient(
  process.env.EXPO_PUBLIC_API_URL ?? "",
  async () => {
    const user = auth.currentUser;
    return user ? user.getIdToken() : null;
  },
);
```

Use the token provider appropriate to the target API. Do not assume every
endpoint accepts the same issuer or credential type; confirm the endpoint's
authentication class before wiring it.

## 4. Example: read current identity

```ts
type CurrentIdentity = {
  id: string;
  email: string;
  displayName: string;
  avatarUrl: string | null;
  phoneNumber: string | null;
  timezone: string;
  locale: string;
  status: string;
};

const identity = await api<CurrentIdentity>("identity/session/");
```

If the app uses a wrapper that exposes a different call signature, adapt this
example rather than duplicating the HTTP transport.

## 5. Verify the running backend

- `GET /` — HTML endpoint directory.
- `GET /api/v1/` — versioned endpoint directory.
- `GET /api/v1/openapi.json` — machine-readable route/method/security document.
- `GET /api/v1/health/` — health endpoint (subject to its configured access policy).

## 6. Error handling

Handle common statuses centrally:
- `400`: request validation failed; show field-level errors where available.
- `401`: refresh/re-resolve the session once, then return to sign-in if still unauthorized.
- `403`: user is authenticated but lacks permission; do not retry automatically.
- `404`: endpoint or resource does not exist; check API version and route.
- `5xx`: transient server failure; show a retry option only for safe/idempotent requests.

Do not log bearer tokens, raw authorization headers, or sensitive response bodies.

## Contract accuracy

The OpenAPI document is generated from the active Django URL resolver. It
currently guarantees route and method metadata, and marks authentication based
on the view/global configuration. It deliberately does not fabricate request
or response schemas. Each domain should add explicit serializers and schema
metadata before those payloads are treated as a stable public contract.
