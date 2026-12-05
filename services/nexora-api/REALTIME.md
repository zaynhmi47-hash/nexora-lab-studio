# Nexora Dating Realtime Transport

## Architecture

- HTTP REST remains the durable command/query API for sending messages, reading conversations, marking messages read, and safety actions.
- Django Channels provides an authenticated WebSocket event stream at `/ws/v1/dating/conversations/{conversation_id}/`.
- Firebase bearer tokens are verified through the existing Nexora Identity provider. Tokens must be sent in the WebSocket Authorization header; query-string tokens are intentionally unsupported.
- A socket is admitted only for an active Nexora account that belongs to the active match/conversation and is not blocked by the counterpart.
- Conversation membership and block state are revalidated on inbound typing/ping frames and before outbound group events. Block and unmatch now schedule a private channel-layer revocation event after the database transaction commits; every socket belonging to the affected pair closes with code `4403` immediately, without exposing the safety action or actor to either client.
- Client-visible event types currently emitted: `message.created`, `receipt.read`, `presence`, `typing`, and `pong`. The internal `access.revoked` channel-layer signal is never forwarded as a chat event; it closes the affected sockets. Message creation and read receipt mutations still go through REST.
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

## Shared Redis connection governance

- When Redis is configured, each authenticated socket must reserve a per-user connection slot before joining its conversation group. The current limit is five concurrent sockets per account.
- Reservations are stored in a Redis sorted set keyed by account ID, expire after 120 seconds, and are refreshed by valid ping frames. Disconnect releases only that socket's reservation; crashed workers are recovered by lease expiry.
- Typing events share an atomic per-account quota of 20 events per 10 seconds; ping events share a quota of 12 per minute across devices and ASGI workers.
- Registry failures fail closed with a temporary-service close code. Development without REDIS_URL retains per-socket guards only; production realtime already requires Redis.
- These limits are conservative defaults and should be tuned from observed traffic before broad rollout.

## Device-scoped conversation presence

- Presence heartbeats now accept a `device_id` (1–128 characters) and persist one row per account, conversation, and client runtime.
- The legacy account-level presence row is maintained as an aggregate for existing push-notification consumers. Clearing one device leaves the aggregate online while another unexpired device session remains active.
- Device sessions are considered online only when their heartbeat is no older than 55 seconds. The mobile client uses one runtime-scoped ID across screen focus and heartbeat renewals.
- The old presence model and default `legacy` device identifier remain supported for older clients during rollout.

## Presence lifecycle and recovery

- Blocking or unmatching a pair immediately marks all device-scoped presence rows for their conversations inactive in the same database transaction that deactivates the match/conversation.
- Stale device sessions are expired after the configured heartbeat freshness window. The cleanup service reconciles the legacy aggregate row without clearing another fresh device session.
- Run `python manage.py cleanup_dating_presence --ttl-seconds 55` from the API service directory on a one-minute scheduler (for example, Celery Beat or the deployment scheduler). The command is safe to rerun and reports the number of expired sessions.
- The online query still applies the 55-second freshness filter, so stale sessions are not displayed as online even if the periodic cleanup has not run yet.
- Logout/session revocation should call the presence clear API for the current runtime when the client is able to do so. A force-closed app or lost network is recovered by expiry.

## Realtime safety revocation

- Block and unmatch deactivate the match/conversation and device-presence sessions in the same database transaction. A channel-layer event is queued with `transaction.on_commit`, so sockets are not revoked before the safety change is durable.
- The consumer closes both participants' sockets for each affected conversation with close code `4403`. It sends no block/unmatch reason, initiator identity, or other safety metadata to the client.
- The native mobile client clears its local typing timeout and connected state on `4403`, surfaces the typed `access_revoked` transport error to its caller, and does not reconnect that conversation. REST endpoints continue to enforce membership and block state independently.
- This signal depends on the configured Channels layer. Production realtime must use the existing Redis-backed channel layer; deployments without a functioning channel layer still retain REST authorization enforcement, but cannot guarantee immediate cross-worker socket closure.
- Firebase token revocation/logout is not yet proactively broadcast to open sockets. It remains a separate session-lifecycle task; REST authorization and reconnect authentication remain authoritative.
## Identity session revalidation

- The WebSocket auth middleware verifies the Firebase ID token at connection time with revocation checking and keeps the credential only in the connection scope for bounded revalidation.
- While the socket remains open, an independent server-side task re-verifies the Firebase ID token every 60 seconds using the provider's revocation-aware verification, then confirms that the provider account still belongs to the same active internal Nexora user. This check does not depend on client ping traffic.
- A failed, expired, revoked, unlinked, or disabled identity closes the socket with code `4401`. The native mobile client clears local typing state, emits `session_revoked`, and does not reconnect that socket automatically.
- Mobile continues to send a ping every 30 seconds for connection liveness and Redis lease refresh. Identity revalidation is independent of those pings and runs on the server at the configured interval; it is bounded detection, not an instantaneous provider push.
- The existing Identity session revocation API revokes Firebase refresh tokens. Existing ID tokens are rejected by the periodic `check_revoked=True` verification; all device sessions for that Firebase identity are affected by the current provider-level revocation behavior.
- The server-side revalidation task is cancelled when the socket disconnects. A provider outage fails closed at the next check. Retain ASGI/proxy idle timeouts and REST authorization on every durable action.
- Disconnect cleanup is safe when a socket closes before Redis connection admission completes; the consumer treats an absent reservation flag as no reservation to release. This avoids cleanup errors on early rejection, cancellation, and partially initialized test/client lifecycles.