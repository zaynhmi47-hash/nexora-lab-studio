"""Redis-backed admission control for dating realtime connections and events."""
from __future__ import annotations

from django.conf import settings
from redis.asyncio import Redis

_CONNECTION_TTL_SECONDS = 120
_MAX_CONNECTIONS_PER_USER = 5
_redis: Redis | None = None

_RESERVE_SCRIPT = """
local key = KEYS[1]
local member = ARGV[1]
local now = tonumber(ARGV[2])
local expires = tonumber(ARGV[3])
local limit = tonumber(ARGV[4])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - expires)
if redis.call('ZSCORE', key, member) then
  redis.call('ZADD', key, now, member)
  redis.call('EXPIRE', key, expires)
  return 1
end
if redis.call('ZCARD', key) >= limit then
  return 0
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, expires)
return 1
"""

_EVENT_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local count = redis.call('INCR', key)
if count == 1 then redis.call('EXPIRE', key, window) end
if count > limit then return 0 end
return 1
"""


class ConnectionRegistryUnavailable(RuntimeError):
    pass


def _client() -> Redis:
    global _redis
    url = getattr(settings, "REDIS_URL", "")
    if not url:
        raise ConnectionRegistryUnavailable("Redis is required for realtime connection governance.")
    if _redis is None:
        _redis = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
    return _redis


async def reserve_connection(*, user_id: str, connection_id: str) -> bool:
    """Atomically reserve one of the user's bounded active connection slots."""
    try:
        result = await _client().eval(
            _RESERVE_SCRIPT, 1, f"dating:realtime:connections:{user_id}",
            connection_id, __import__("time").time(), _CONNECTION_TTL_SECONDS,
            _MAX_CONNECTIONS_PER_USER,
        )
        return bool(result)
    except Exception as exc:
        raise ConnectionRegistryUnavailable("Realtime connection registry is unavailable.") from exc


async def refresh_connection(*, user_id: str, connection_id: str) -> None:
    try:
        await _client().eval(
            _RESERVE_SCRIPT, 1, f"dating:realtime:connections:{user_id}",
            connection_id, __import__("time").time(), _CONNECTION_TTL_SECONDS,
            _MAX_CONNECTIONS_PER_USER,
        )
    except Exception as exc:
        raise ConnectionRegistryUnavailable("Realtime connection registry is unavailable.") from exc


async def release_connection(*, user_id: str, connection_id: str) -> None:
    try:
        await _client().zrem(f"dating:realtime:connections:{user_id}", connection_id)
    except Exception as exc:
        raise ConnectionRegistryUnavailable("Realtime connection registry is unavailable.") from exc


async def allow_event(*, user_id: str, event: str, window_seconds: int, limit: int) -> bool:
    """Apply an atomic per-user quota shared by all ASGI workers and devices."""
    try:
        result = await _client().eval(
            _EVENT_SCRIPT, 1, f"dating:realtime:events:{user_id}:{event}",
            __import__("time").time(), window_seconds, limit,
        )
        return bool(result)
    except Exception as exc:
        raise ConnectionRegistryUnavailable("Realtime event limiter is unavailable.") from exc
