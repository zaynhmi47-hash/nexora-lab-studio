import pytest
from asgiref.sync import async_to_sync

from apps.dating_social_professional.models import (
    DatingBlock,
    DatingConversation,
    DatingMatch,
)
from apps.identity.models import NexoraUser
from infrastructure.realtime.django_channels import (
    conversation_group_name,
    publish_conversation_event,
)
from apps.dating_social_professional.realtime import _can_access_conversation


def test_conversation_group_name_is_scoped_and_stable():
    conversation_id = "6b3c3d88-2b64-4b1d-8d8e-33b2a9b6e4c1"
    assert conversation_group_name(conversation_id) == f"dating.conversation.{conversation_id}"


def test_publisher_emits_only_to_the_conversation_group(monkeypatch):
    class RecordingLayer:
        def __init__(self):
            self.calls = []

        async def group_send(self, group, event):
            self.calls.append((group, event))

    layer = RecordingLayer()
    monkeypatch.setattr(
        "infrastructure.realtime.django_channels.get_channel_layer",
        lambda: layer,
    )
    publish_conversation_event(
        conversation_id="conversation-1",
        event_type="message.created",
        payload={"message": {"id": "message-1"}},
    )
    assert layer.calls == [
        (
            "dating.conversation.conversation-1",
            {
                "type": "dating.event",
                "event": {"type": "message.created", "message": {"id": "message-1"}},
            },
        )
    ]


@pytest.mark.django_db(transaction=True)
def test_websocket_access_requires_active_member_and_no_block():
    user_a = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="A")
    user_b = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="B")
    outsider = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Outsider")
    first, second = sorted((user_a.id, user_b.id), key=str)
    match = DatingMatch.objects.create(user_a_id=first, user_b_id=second, active=True)
    conversation = DatingConversation.objects.create(match=match, active=True)

    can_access = async_to_sync(_can_access_conversation)
    assert can_access(user_id=user_a.id, conversation_id=conversation.id) is True
    assert can_access(user_id=outsider.id, conversation_id=conversation.id) is False

    DatingBlock.objects.create(blocker=user_a, blocked=user_b)
    assert can_access(user_id=user_a.id, conversation_id=conversation.id) is False

    DatingBlock.objects.filter(blocker=user_a, blocked=user_b).delete()
    match.active = False
    match.save(update_fields=["active", "updated_at"])
    assert can_access(user_id=user_a.id, conversation_id=conversation.id) is False
