from __future__ import annotations

import logging
import time
from uuid import UUID

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser
from .conversation_service import DatingConversationService
from .models import DatingBlock, DatingConversation

logger = logging.getLogger(__name__)


@database_sync_to_async
def _can_access_conversation(*, user_id, conversation_id) -> bool:
    conversation = DatingConversation.objects.select_related(
        "match", "match__user_a", "match__user_b"
    ).filter(
        id=conversation_id,
        active=True,
        match__active=True,
        match__user_a__status=NexoraUser.Status.ACTIVE,
        match__user_b__status=NexoraUser.Status.ACTIVE,
    ).first()
    if not conversation or user_id not in {conversation.match.user_a_id, conversation.match.user_b_id}:
        return False
    return not DatingBlock.objects.filter(
        Q(blocker_id=conversation.match.user_a_id, blocked_id=conversation.match.user_b_id)
        | Q(blocker_id=conversation.match.user_b_id, blocked_id=conversation.match.user_a_id)
    ).exists()


@database_sync_to_async
def _set_socket_presence(*, user, conversation_id, active: bool):
    if active:
        DatingConversationService.set_presence(actor=user, conversation_id=conversation_id)
    else:
        DatingConversationService.clear_presence(actor=user, conversation_id=conversation_id)


class DatingConversationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.last_typing_event_at = 0.0
        self.user = self.scope.get("user")
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        if not self.user or getattr(self.user, "status", None) != NexoraUser.Status.ACTIVE:
            await self.close(code=4401)
            return
        try:
            UUID(str(self.conversation_id))
        except (TypeError, ValueError):
            await self.close(code=4404)
            return
        if not await _can_access_conversation(user_id=self.user.id, conversation_id=self.conversation_id):
            await self.close(code=4404)
            return
        self.group_name = f"dating.conversation.{self.conversation_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        try:
            await _set_socket_presence(user=self.user, conversation_id=self.conversation_id, active=True)
        except ValueError:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
            await self.close(code=4404)
            return
        await self.accept()
        await self.send_json({"type": "connection.ready", "conversationId": str(self.conversation_id), "serverTime": timezone.now().isoformat()})

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if getattr(self, "user", None) and hasattr(self, "conversation_id"):
            try:
                await _set_socket_presence(user=self.user, conversation_id=self.conversation_id, active=False)
            except Exception:
                logger.exception("Could not clear dating socket presence.")

    async def receive_json(self, content, **kwargs):
        if not await _can_access_conversation(user_id=self.user.id, conversation_id=self.conversation_id):
            await self.close(code=4404)
            return
        event_type = content.get("type") if isinstance(content, dict) else None
        if event_type not in {"typing.start", "typing.stop"}:
            await self.send_json({"type": "error", "code": "unsupported_event"})
            return
        now = time.monotonic()
        if event_type == "typing.start" and now - self.last_typing_event_at < 1.0:
            return
        self.last_typing_event_at = now
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "dating.event",
                "event": {"type": event_type, "userId": str(self.user.id), "conversationId": str(self.conversation_id)},
                "exclude_channel": self.channel_name,
            },
        )

    async def dating_event(self, event):
        if not await _can_access_conversation(user_id=self.user.id, conversation_id=self.conversation_id):
            await self.close(code=4404)
            return
        if event.get("exclude_channel") == self.channel_name:
            return
        await self.send_json(event["event"])
