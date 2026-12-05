# Day-Date realtime transport

## Architecture

- Django REST remains the durable source of truth for message creation, idempotency, read receipts, safety actions, and conversation presence.
- Django Channels WebSockets provide best-effort delivery for `message.created`, `receipt.read`, `typing`, and `presence` events.
- Native mobile clients authenticate with a Firebase bearer token in the WebSocket Authorization header. Browser clients retain HTTP polling because browser WebSocket header support is not portable in the current client.
- The consumer checks active match/conversation membership and block state at connection, inbound frames, and outbound delivery. Firebase identity is independently revalidated every 60 seconds.
- Block and unmatch revoke active sockets after the database transaction commits. The client does not reconnect after session or access revocation.

## Rollout controls

Realtime is disabled by default:

```env
DATING_REALTIME_ENABLED=False
REDIS_URL=
```

Enable only after deploying an ASGI server and a shared Redis service:

```env
DATING_REALTIME_ENABLED=True
REDIS_URL=redis://<host>:6379/0
```

Redis is required for multi-worker channel groups and shared connection governance. The in-memory channel layer is development-only and single-process. When Redis governance is unavailable, new sockets fail closed; REST and polling remain available.

## Limits and operations

- Maximum five active sockets per Nexora account, with a 120-second Redis lease renewed by 30-second client pings.
- Typing events: 20 per 10 seconds per account. Ping events: 12 per minute per account.
- Device presence is scoped to a client runtime. Aggregate presence is maintained for legacy consumers.
- Run `python manage.py cleanup_dating_presence --ttl-seconds 55` from a scheduler to expire abandoned sessions and reconcile aggregate presence. Django does not schedule this command automatically.
- Mobile chat retains five-second HTTP polling as fallback and cache reconciliation after reconnect.
- Delivery is not guaranteed while offline or when the socket is disconnected. The persistent mobile outbox plus REST idempotency handles retries; the OS is not being used as a guaranteed background delivery queue.


## Regression coverage

The Day-Date API suite covers runtime-scoped presence (including multiple active runtimes), stale-session expiry and aggregate reconciliation, message/read-receipt broadcasts after transaction commit, and safety revocation after commit. Consumer tests cover event delivery authorization, inactive relationship closure, identity-session revocation, and non-disclosure of safety-action details.
