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
