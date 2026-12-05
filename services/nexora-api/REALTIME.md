# Nexora Dating Realtime Transport

## Architecture

- HTTP REST remains the durable command/query API for sending messages, reading conversations, marking messages read, and safety actions.
- Django Channels provides an authenticated WebSocket event stream at `/ws/v1/dating/conversations/{conversation_id}/`.
- Firebase bearer tokens are verified through the existing Nexora Identity provider. Tokens must be sent in the WebSocket Authorization header; query-string tokens are intentionally unsupported.
- A socket is admitted only for an active Nexora account that belongs to the active match/conversation and is not blocked by the counterpart.
- Conversation membership and block state are revalidated on inbound typing/ping frames and before outbound group events. A terminal relationship change closes the socket on the next event.
- Event types currently emitted: `message.created`, `receipt.read`, `presence`, `typing`, and `pong`. Message creation and read receipt mutations still go through REST.
- The mobile client reconnects with bounded backoff, reconciles query caches after reconnect, and retains REST polling when WebSocket is disconnected or on Expo Web.

## Rollout

Set the following server environment variables only after provisioning Redis and an ASGI deployment:

```env
DATING_REALTIME_ENABLED=True
REDIS_URL=redis://<host>:6379/0
```

Production settings reject realtime enablement without `REDIS_URL`. The channel layer uses Redis so events can cross ASGI worker processes. The in-memory channel layer is suitable only for local single-process development and tests; it must not be used as a multi-worker production transport.

Run the API with an ASGI server (Daphne/Uvicorn) using `config.asgi:application`. Keep `DATING_REALTIME_ENABLED=False` until Redis, TLS/WSS termination, allowed hosts, and ASGI worker health checks have been configured.

## Operational limitations

- The WebSocket is an event transport, not a message-write protocol. REST idempotency remains the delivery guarantee.
- Typing and socket presence are ephemeral; presence UI is hydrated from the existing heartbeat record and can be stale for up to its expiry window.
- Browser WebSocket auth headers are not portable, so Expo Web uses REST polling in this version.
- No background push or offline guarantee is implied by a connected socket. Push delivery and the persistent local outbox remain separate systems.


## Reliability and abuse controls

- A WebSocket connect/disconnect is not a user-presence transition. Multiple devices or reconnecting sessions can share the same account; only the authenticated REST heartbeat controls the stored presence state. Disconnect sends a final typing=false event, then removes that socket from the conversation group.
- Typing frames are throttled per socket connection (minimum 750 ms between frames), and the payload must contain a real boolean state. Ping frames are throttled to one per five seconds. Frames whose serialized content exceeds 2 KiB are closed.
- Mobile sends one typing=true event per typing burst and sends typing=false on explicit stop or after an idle timeout. The UI expires stale online state after the 55-second heartbeat freshness window.
- Per-socket limits protect a single connection but are not a fleet-wide per-user quota. Add Redis-backed user quotas and connection admission limits before broad public rollout.


## Multi-device presence and connection governance

- Presence writes require a UUID `session_id`. The mobile client persists a separate identifier per conversation in SecureStore and sends it on heartbeat and cleanup.
- `DatingConversationPresenceSession` stores one lease per user/session. Clearing one device lease leaves the user online while another fresh lease remains active for that conversation.
- Online checks and push-notification suppression use session leases with a freshness window; the legacy one-row presence record remains only as a compatibility projection.
- Block and unmatch revoke all active leases for the affected conversation. Abrupt app termination is handled by the 55-second freshness window.
- Redis connection admission uses a per-user sorted-set lease shared across ASGI workers. The default maximum is five concurrent sockets per account; excess connections close with code 4429 and the mobile client falls back to REST polling.
- Socket clients refresh their connection lease with a ping every 30 seconds. The server lease expires after 90 seconds if heartbeats stop, and disconnect removes the lease.
- Typing events also use a shared Redis per-user throttle (one event per 750 ms) in addition to the per-connection guard. Redis failures fail closed for enabled production realtime connections.
- Settings: `DATING_REALTIME_MAX_CONNECTIONS_PER_USER` (default 5) and `DATING_REALTIME_CONNECTION_LEASE_SECONDS` (default 90).
