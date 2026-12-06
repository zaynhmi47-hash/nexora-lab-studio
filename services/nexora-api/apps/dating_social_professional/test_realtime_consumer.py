import time
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase, override_settings

from apps.dating_social_professional.consumers import DatingConversationConsumer, _is_adult_birth_date


class DatingRealtimeConsumerReliabilityTests(SimpleTestCase):
    def test_realtime_requires_known_adult_birth_date(self):
        self.assertTrue(_is_adult_birth_date(date(1995, 1, 1)))
        self.assertFalse(_is_adult_birth_date(date(2010, 1, 1)))
        self.assertFalse(_is_adult_birth_date(None))

    def build_consumer(self):
        consumer = DatingConversationConsumer()
        consumer.user = SimpleNamespace(id=uuid4())
        consumer.group_name = "dating_conversation_test"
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


    def test_revoked_identity_session_closes_socket(self):
        consumer = self.build_consumer()
        consumer.firebase_id_token = "revoked-token"
        consumer._identity_session_is_valid = AsyncMock(return_value=False)

        valid = async_to_sync(consumer._revalidate_identity_session)()

        self.assertFalse(valid)
        consumer._identity_session_is_valid.assert_awaited_once()
        consumer.close.assert_awaited_once_with(code=4401)

    def test_valid_identity_session_keeps_socket_open(self):
        consumer = self.build_consumer()
        consumer.firebase_id_token = "valid-token"
        consumer._identity_session_is_valid = AsyncMock(return_value=True)

        valid = async_to_sync(consumer._revalidate_identity_session)()

        self.assertTrue(valid)
        consumer._identity_session_is_valid.assert_awaited_once()
        consumer.close.assert_not_awaited()

    def test_safety_revocation_closes_affected_socket(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.access_revoked)({
            "user_ids": [str(consumer.user.id)],
        })

        consumer.close.assert_awaited_once_with(code=4403)


    def test_chat_event_delivers_message_payload_after_access_check(self):
        consumer = self.build_consumer()
        payload = {
            "type": "message.created",
            "message": {"id": "message-1", "body": "Hello"},
        }

        async_to_sync(consumer.chat_event)({"payload": payload})

        consumer._can_access.assert_awaited_once()
        consumer.send_json.assert_awaited_once_with(payload)
        consumer.close.assert_not_awaited()

    def test_chat_event_closes_socket_when_relationship_is_no_longer_active(self):
        consumer = self.build_consumer()
        consumer._can_access = AsyncMock(return_value=False)

        async_to_sync(consumer.chat_event)({
            "payload": {"type": "message.created", "message": {"id": "private"}},
        })

        consumer.send_json.assert_not_awaited()
        consumer.close.assert_awaited_once_with(code=4403)

    def test_safety_revocation_does_not_disclose_reason_to_client(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.access_revoked)({
            "user_ids": [str(consumer.user.id)],
            "reason": "blocked_by_counterpart",
            "actor_id": "sensitive-actor-id",
        })

        consumer.close.assert_awaited_once_with(code=4403)
        consumer.send_json.assert_not_awaited()


    @override_settings(DATING_REALTIME_ENABLED=True, DEBUG=False, REDIS_URL="")
    def test_production_realtime_fails_closed_without_shared_redis(self):
        consumer = self.build_consumer()

        async_to_sync(consumer.connect)()

        consumer.close.assert_awaited_once_with(code=1013)


    @override_settings(DATING_REALTIME_ENABLED=True, DEBUG=True, REDIS_URL="")
    def test_missing_identity_closes_socket_with_authentication_code(self):
        from django.contrib.auth.models import AnonymousUser

        consumer = DatingConversationConsumer()
        consumer.scope = {
            "user": AnonymousUser(),
            "firebase_id_token": None,
            "url_route": {"kwargs": {"conversation_id": "00000000-0000-4000-8000-000000000001"}},
        }
        consumer.close = AsyncMock()

        async_to_sync(consumer.connect)()

        consumer.close.assert_awaited_once_with(code=4401)
