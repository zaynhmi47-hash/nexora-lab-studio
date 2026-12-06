from __future__ import annotations

import asyncio
import re
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.db.models import Q
from django.conf import settings

from apps.identity.models import IdentityProviderAccount, NexoraUser
from infrastructure.firebase.registry import FirebaseProviderRegistry
from apps.dating_social_professional.models import DatingBlock, DatingConversation, DatingConversationPresence, DatingDevicePresence
from django.utils import timezone
from datetime import timedelta

from infrastructure.realtime.connection_registry import (
    ConnectionRegistryUnavailable,
    allow_event,
    refresh_connection,
    release_connection,
    reserve_connection,
)


IDENTITY_REVALIDATION_INTERVAL_SECONDS = 60


CONVERSATION_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$")


def _is_adult_birth_date(birth_date):
    if birth_date is None:
        return False
    today = timezone.localdate()
    age = today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )
    return age >= 18


class DatingConversationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        if not settings.DATING_REALTIME_ENABLED:
            await self.close(code=4404)
            return
        # Production must never silently fall back to process-local channel
        # state, which would bypass shared connection governance across workers.
        if not settings.DEBUG and not settings.REDIS_URL:
            await self.close(code=1013)
            return
        self.user = self.scope.get("user")
        self.firebase_id_token = self.scope.get("firebase_id_token")
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        if not getattr(self.user, "is_authenticated", False):
            await self.close(code=4401)
            return
        if not await self._can_access():
            await self.close(code=4403)
            return
        self.group_name = f"dating_conversation_{self.conversation_id.replace('-', '')}"
        self._registry_reserved = False
        if settings.REDIS_URL:
            try:
                admitted = await reserve_connection(
                    user_id=str(self.user.id), connection_id=self.channel_name
                )
            except ConnectionRegistryUnavailable:
                await self.close(code=1013)
                return
            if not admitted:
                await self.close(code=4429)
                return
            self._registry_reserved = True
        self._last_typing_at = 0.0
        self._last_ping_at = 0.0
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        self._identity_revalidation_task = asyncio.create_task(self._identity_revalidation_loop())
        counterpart_online = await self._counterpart_is_online()
        await self.send_json({"type": "presence", "userId": str(await self._counterpart_id()), "online": counterpart_online})
        
    async def disconnect(self, close_code):
        revalidation_task = getattr(self, "_identity_revalidation_task", None)
        if revalidation_task and not revalidation_task.done():
            revalidation_task.cancel()
        if getattr(self, "_registry_reserved", False):
            try:
                await release_connection(
                    user_id=str(self.user.id), connection_id=self.channel_name
                )
            except ConnectionRegistryUnavailable:
                # The lease expires automatically; do not mask socket cleanup.
                pass
        if getattr(self, "group_name", None):
            # A socket closing does not mean the user is offline: another
            # device or app session may still be active. Presence is driven
            # only by the authenticated REST heartbeat.
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "chat.event", "payload": {"type": "typing", "userId": str(self.user.id), "active": False}},
            )
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if not await self._can_access():
            await self.close(code=4403)
            return
        if not isinstance(content, dict):
            await self.close(code=4400)
            return
        if len(str(content)) > 2048:
            await self.close(code=4400)
            return
        event_type = content.get("type")
        now = time.monotonic()
        if event_type == "typing":
            active = content.get("active")
            if not isinstance(active, bool):
                await self.close(code=4400)
                return
            if now - self._last_typing_at < 0.75:
                return
            self._last_typing_at = now
            if settings.REDIS_URL:
                try:
                    if not await allow_event(
                        user_id=str(self.user.id), event="typing",
                        window_seconds=10, limit=20,
                    ):
                        return
                except ConnectionRegistryUnavailable:
                    await self.close(code=1013)
                    return
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "chat.event", "payload": {"type": "typing", "userId": str(self.user.id), "active": active}},
            )
        elif event_type == "ping":
            if now - self._last_ping_at < 5:
                return
            self._last_ping_at = now
            if settings.REDIS_URL:
                try:
                    await refresh_connection(
                        user_id=str(self.user.id), connection_id=self.channel_name
                    )
                    if not await allow_event(
                        user_id=str(self.user.id), event="ping",
                        window_seconds=60, limit=12,
                    ):
                        return
                except ConnectionRegistryUnavailable:
                    await self.close(code=1013)
                    return
            await self.send_json({"type": "pong"})
        else:
            await self.send_json({"type": "error", "code": "unsupported_event"})

    async def access_revoked(self, event):
        # Do not disclose which safety action occurred or who initiated it.
        revoked_user_ids = {str(value) for value in event.get("user_ids", [])}
        if str(self.user.id) in revoked_user_ids or not await self._can_access():
            await self.close(code=4403)

    async def chat_event(self, event):
        if not await self._can_access():
            await self.close(code=4403)
            return
        payload = event.get("payload", {})
        if payload.get("userId") == str(self.user.id) and payload.get("type") in {"typing", "presence"}:
            return
        await self.send_json(payload)

    async def _identity_revalidation_loop(self):
        """Independently re-check long-lived sockets, even without client pings."""
        try:
            while True:
                await asyncio.sleep(IDENTITY_REVALIDATION_INTERVAL_SECONDS)
                if not await self._revalidate_identity_session():
                    self._identity_revalidation_task = None
                    return
        except asyncio.CancelledError:
            raise

    async def _revalidate_identity_session(self):
        if not self.firebase_id_token or not await self._identity_session_is_valid():
            await self.close(code=4401)
            return False
        return True

    @database_sync_to_async
    def _identity_session_is_valid(self):
        """Re-check Firebase revocation and the linked internal account."""
        try:
            claims = FirebaseProviderRegistry().identity().verify_token(self.firebase_id_token)
            account = IdentityProviderAccount.objects.select_related("user").filter(
                provider=claims.provider,
                provider_subject=claims.provider_subject,
                deleted_at__isnull=True,
                user_id=self.user.id,
                user__deleted_at__isnull=True,
                user__status=NexoraUser.Status.ACTIVE,
            ).first()
            return account is not None and _is_adult_birth_date(account.user.birth_date)
        except Exception:
            # Fail closed on provider, database, or identity lookup failures.
            return False

    @database_sync_to_async
    def _counterpart_id(self):
        conversation = DatingConversation.objects.select_related("match").get(id=self.conversation_id)
        return conversation.match.user_b_id if conversation.match.user_a_id == self.user.id else conversation.match.user_a_id

    @database_sync_to_async
    def _counterpart_is_online(self):
        conversation = DatingConversation.objects.select_related("match").get(id=self.conversation_id)
        other_id = conversation.match.user_b_id if conversation.match.user_a_id == self.user.id else conversation.match.user_a_id
        return DatingDevicePresence.objects.filter(
            user_id=other_id,
            conversation_id=self.conversation_id,
            active=True,
            last_seen_at__gte=timezone.now() - timedelta(seconds=55),
        ).exists()

    @database_sync_to_async
    def _can_access(self):
        if not CONVERSATION_ID.fullmatch(self.conversation_id):
            return False
        conversation = DatingConversation.objects.select_related(
            "match", "match__user_a", "match__user_b"
        ).filter(
            id=self.conversation_id,
            active=True,
            match__active=True,
            match__user_a__status=NexoraUser.Status.ACTIVE,
            match__user_b__status=NexoraUser.Status.ACTIVE,
        ).first()
        if not conversation or self.user.id not in {
            conversation.match.user_a_id, conversation.match.user_b_id
        }:
            return False
        if not _is_adult_birth_date(conversation.match.user_a.birth_date):
            return False
        if not _is_adult_birth_date(conversation.match.user_b.birth_date):
            return False
        other_id = (
            conversation.match.user_b_id
            if conversation.match.user_a_id == self.user.id
            else conversation.match.user_a_id
        )
        return not DatingBlock.objects.filter(
            Q(blocker_id=self.user.id, blocked_id=other_id)
            | Q(blocker_id=other_id, blocked_id=self.user.id)
        ).exists()
