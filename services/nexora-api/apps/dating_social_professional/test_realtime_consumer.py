import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase

from apps.dating_social_professional.consumers import DatingConversationConsumer


class DatingRealtimeConsumerReliabilityTests(SimpleTestCase):
    def build_consumer(self):
        consumer = DatingConversationConsumer()
        consumer.user = SimpleNamespace(id=uuid4())
        consumer.group_name = "dating_conversation_test"
        consumer.group_joined = True
        consumer.channel_name = "test-channel"
        consumer._can_access = AsyncMock(return_value=True)
        consumer.channel_layer = SimpleNamespace(
            group_send=AsyncMock(),
            group_discard=AsyncMock(),
        )
        consumer.close = AsyncMock()
        consumer.send_json = AsyncMock()
        consumer._last_typing_at = 0.0
        consumer._last_ping_at = 0.0
        consumer.connection_lease = SimpleNamespace(
            allow_typing=AsyncMock(return_value=True),
            refresh=AsyncMock(return_value=True),
            release=AsyncMock(),
        )
        return consumer

    def test_typing_frame_requires_boolean_state(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.receive_json)({"type": "typing", "active": "false"})

        consumer.close.assert_awaited_once_with(code=4400)
        consumer.channel_layer.group_send.assert_not_awaited()

    def test_typing_frames_are_throttled_per_connection(self):
        consumer = self.build_consumer()
        consumer._last_typing_at = time.monotonic()

        async_to_sync(consumer.receive_json)({"type": "typing", "active": True})

        consumer.channel_layer.group_send.assert_not_awaited()

    def test_disconnect_clears_typing_without_claiming_user_is_offline(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.disconnect)(1000)

        consumer.channel_layer.group_send.assert_awaited_once()
        event = consumer.channel_layer.group_send.await_args.args[1]["payload"]
        self.assertEqual(event, {
            "type": "typing",
            "userId": str(consumer.user.id),
            "active": False,
        })
        consumer.channel_layer.group_discard.assert_awaited_once_with(
            consumer.group_name, consumer.channel_name
        )
        consumer.connection_lease.release.assert_awaited_once()

    def test_ping_refreshes_shared_connection_lease(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.receive_json)({"type": "ping"})

        consumer.connection_lease.refresh.assert_awaited_once()
        consumer.send_json.assert_awaited_once_with({"type": "pong"})

    def test_typing_uses_shared_per_user_rate_limit(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.receive_json)({"type": "typing", "active": True})

        consumer.connection_lease.allow_typing.assert_awaited_once()
        consumer.channel_layer.group_send.assert_awaited_once()

    def test_typing_stop_is_not_dropped_by_start_rate_limit(self):
        consumer = self.build_consumer()
        consumer._last_typing_at = time.monotonic()

        async_to_sync(consumer.receive_json)({"type": "typing", "active": False})

        consumer.connection_lease.allow_typing.assert_not_awaited()
        consumer.channel_layer.group_send.assert_awaited_once()
