from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.test import SimpleTestCase, override_settings

from config.asgi import application


class DatingRealtimeAuthenticationTests(SimpleTestCase):
    @override_settings(DATING_REALTIME_ENABLED=True)
    def test_websocket_rejects_missing_firebase_bearer_token(self):
        communicator = WebsocketCommunicator(
            application,
            "/ws/v1/dating/conversations/00000000-0000-4000-8000-000000000001/",
        )
        connected, _ = async_to_sync(communicator.connect)()
        self.assertFalse(connected)

    @override_settings(DATING_REALTIME_ENABLED=False)
    def test_websocket_is_disabled_until_rollout_is_enabled(self):
        communicator = WebsocketCommunicator(
            application,
            "/ws/v1/dating/conversations/00000000-0000-4000-8000-000000000001/",
        )
        connected, _ = async_to_sync(communicator.connect)()
        self.assertFalse(connected)


    @override_settings(DATING_REALTIME_ENABLED=True, DEBUG=False, REDIS_URL="")
    def test_production_websocket_fails_closed_without_shared_redis(self):
        communicator = WebsocketCommunicator(
            application,
            "/ws/v1/dating/conversations/00000000-0000-4000-8000-000000000001/",
        )
        connected, close_code = async_to_sync(communicator.connect)()
        self.assertFalse(connected)
        self.assertEqual(close_code, 1013)
