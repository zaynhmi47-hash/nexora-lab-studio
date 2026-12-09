from types import SimpleNamespace

from infrastructure.common.types import MessagePayload, MessageRequest, MessageTarget
from infrastructure.firebase.providers.messaging import FirebaseMessagingProvider


class FakeMessagingClient:
    def __init__(self):
        self.sent = None

    class Notification:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class AndroidNotification:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class AndroidConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Message:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def send(self, message, app=None):
        self.sent = message
        return "projects/test/messages/message-id"


def test_android_notification_tag_is_passed_to_fcm_message():
    client = FakeMessagingClient()
    provider = FirebaseMessagingProvider(app=object(), messaging_client=client)

    result = provider.send(MessageRequest(
        target=MessageTarget(kind="token", value="fake-device-token"),
        payload=MessagePayload(
            title="Incident",
            body="Review required",
            data={"type": "security_incident"},
            notification_tag="nexora-incident-123",
        ),
    ))

    assert result.accepted is True
    assert result.provider_message_id.endswith("message-id")
    assert client.sent.kwargs["android"].kwargs["notification"].kwargs == {
        "tag": "nexora-incident-123"
    }


def test_android_notification_tag_is_not_added_when_absent():
    client = FakeMessagingClient()
    provider = FirebaseMessagingProvider(messaging_client=client)

    provider.send(MessageRequest(
        target=MessageTarget(kind="token", value="fake-device-token"),
        payload=MessagePayload(title="Incident", body="Review required"),
    ))

    assert "android" not in client.sent.kwargs
