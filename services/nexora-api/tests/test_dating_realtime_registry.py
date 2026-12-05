from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from infrastructure.realtime import connection_registry


class RedisConnectionRegistryTests(IsolatedAsyncioTestCase):
    async def test_reserve_returns_false_when_user_connection_limit_is_reached(self):
        redis = AsyncMock()
        redis.eval = AsyncMock(return_value=0)
        with patch.object(connection_registry, "_client", return_value=redis):
            admitted = await connection_registry.reserve_connection(
                user_id="user-1", connection_id="socket-1"
            )
        self.assertFalse(admitted)

    async def test_reserve_accepts_connection_when_capacity_exists(self):
        redis = AsyncMock()
        redis.eval = AsyncMock(return_value=1)
        with patch.object(connection_registry, "_client", return_value=redis):
            admitted = await connection_registry.reserve_connection(
                user_id="user-1", connection_id="socket-1"
            )
        self.assertTrue(admitted)

    async def test_release_removes_only_the_calling_socket(self):
        redis = AsyncMock()
        with patch.object(connection_registry, "_client", return_value=redis):
            await connection_registry.release_connection(
                user_id="user-1", connection_id="socket-2"
            )
        redis.zrem.assert_awaited_once_with(
            "dating:realtime:connections:user-1", "socket-2"
        )

    async def test_shared_event_quota_is_atomic_redis_operation(self):
        redis = AsyncMock()
        redis.eval = AsyncMock(return_value=0)
        with patch.object(connection_registry, "_client", return_value=redis):
            allowed = await connection_registry.allow_event(
                user_id="user-1", event="typing", window_seconds=10, limit=20
            )
        self.assertFalse(allowed)
        self.assertEqual(redis.eval.await_args.args[1], 1)
