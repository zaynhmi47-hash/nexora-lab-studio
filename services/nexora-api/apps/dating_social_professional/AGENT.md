# Dating Social Professional — Backend Domain Owner

This Django domain owns dating-specific profile, discovery, swipe and match behavior. Shared identity, authorization, notifications, audit, files and provider adapters remain owned by Nexora Core.

## Invariants
- NexoraUser is the canonical actor identity.
- Firebase UID/provider subjects are never dating-domain primary keys.
- Swipe writes are idempotent per actor/target pair.
- A match exists only after reciprocal likes.
- Client state never authorizes access or decides the authoritative match result.
- Block/report/safety enforcement must be introduced before production messaging.

## Service-ready boundary
Keep business rules in services, persistence in models/repositories as the domain grows, and HTTP concerns in api.py. Do not introduce Kafka or a microservice until an operational requirement exists.


## Realtime conversation transport
- ASGI WebSockets are transport only. Message creation remains on the authenticated REST endpoint and is protected by the same active-match, block, throttle, and idempotency rules.
- Authenticate the socket with a verified Firebase bearer token resolved through the canonical Nexora identity service. Never accept a client-supplied user ID as identity.
- Authorize conversation membership, active account/match state, and block state on connect and again before processing or forwarding every event.
- Publish message, read-receipt, and presence events only after the database transaction commits. Redis/channel-layer delivery is best-effort; REST remains authoritative and clients must reconcile missed events.
- Typing events are ephemeral, rate-limited, and must not be persisted.
- Production ASGI deployments require a shared Redis channel layer configured by `REALTIME_REDIS_URL`. The in-memory layer is only for development and tests; never use it across production workers.
