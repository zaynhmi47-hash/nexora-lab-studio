from __future__ import annotations

import time
from uuid import uuid4

from django.conf import settings
from redis.asyncio import Redis


_ACQUIRE_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local expiry = tonumber(ARGV[2])
local lease_id = ARGV[3]
local max_connections = tonumber(ARGV[4])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
if redis.call('ZCARD', key) >= max_connections then
    return 0
end
redis.call('ZADD', key, expiry, lease_id)
redis.call('EXPIRE', key, math.max(2, math.ceil((expiry - now) * 2)))
return 1
"""

_REFRESH_SCRIPT = """
local key = KEYS[1]
local lease_id = ARGV[1]
local now = tonumber(ARGV[2])
local expiry = tonumber(ARGV[3])
if not redis.call('ZSCORE', key, lease_id) then
    return 0
end
redis.call('ZADD', key, expiry, lease_id)
redis.call('EXPIRE', key, math.max(2, math.ceil((expiry - now) * 2)))
return 1
"""

_RELEASE_SCRIPT = """
local key = KEYS[1]
redis.call('ZREM', key, ARGV[1])
if redis.call('ZCARD', key) == 0 then
    redis.call('DEL', key)
end
return 1
"""


class RealtimeConnectionLease:
    """Redis-backed connection admission lease, shared across ASGI workers."""

    def __init__(self, user_id: str, lease_id: str | None = None):
        self.user_id = user_id
        self.lease_id = lease_id or uuid4().hex
        self.key = f"dating:realtime:connections:{user_id}"
        self.ttl = max(60, int(settings.DATING_REALTIME_CONNECTION_LEASE_SECONDS))
        self.client: Redis | None = None

    async def acquire(self) -> bool:
        if not settings.REDIS_URL:
            return bool(settings.DEBUG)
        self.client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
        now = int(time.time())
        result = await self.client.eval(
            _ACQUIRE_SCRIPT, 1, self.key, now, now + self.ttl,
            self.lease_id, max(1, int(settings.DATING_REALTIME_MAX_CONNECTIONS_PER_USER)),
        )
        if not result:
            await self.close()
            return False
        return True

    async def refresh(self) -> bool:
        if self.client is None:
            return bool(settings.DEBUG)
        now = int(time.time())
        result = await self.client.eval(
            _REFRESH_SCRIPT, 1, self.key, self.lease_id, now, now + self.ttl
        )
        return bool(result)

    async def allow_typing(self) -> bool:
        if self.client is None:
            return bool(settings.DEBUG)
        result = await self.client.set(
            f"dating:realtime:typing:{self.user_id}", "1", nx=True, px=750
        )
        return bool(result)

    async def release(self) -> None:
        if self.client is None:
            return
        try:
            await self.client.eval(_RELEASE_SCRIPT, 1, self.key, self.lease_id)
        finally:
            await self.close()

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None
