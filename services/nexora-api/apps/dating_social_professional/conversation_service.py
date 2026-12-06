from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser

from .models import DatingBlock, DatingConversation, DatingConversationPresence, DatingDevicePresence, DatingMatch, DatingMessage
from infrastructure.realtime.events import broadcast_conversation_event
from .notifications.service import DatingNotificationService


class DatingConversationService:
    @staticmethod
    @transaction.atomic
    def get_or_create_for_user(*, actor: NexoraUser, match_id) -> DatingConversation:
        match = DatingMatch.objects.select_for_update().filter(id=match_id, active=True).first()
        if not match or actor.id not in {match.user_a_id, match.user_b_id}:
            raise ValueError("Active match not found.")
        if match.user_a.status != NexoraUser.Status.ACTIVE or match.user_b.status != NexoraUser.Status.ACTIVE:
            raise ValueError("Active match not found.")
        if DatingBlock.objects.filter(
            Q(blocker_id=match.user_a_id, blocked_id=match.user_b_id)
            | Q(blocker_id=match.user_b_id, blocked_id=match.user_a_id)
        ).exists():
            raise ValueError("This conversation is unavailable.")
        # A match can be reactivated after an unmatch or unblock. Never reactivate
        # its previous conversation: create a fresh conversation boundary so old
        # messages remain attached to the inactive relationship cycle.
        conversation = DatingConversation.objects.filter(match=match, active=True).order_by("-created_at").first()
        if conversation is None:
            conversation = DatingConversation.objects.create(match=match, active=True)
        return conversation

    @staticmethod
    @transaction.atomic
    def send(*, actor: NexoraUser, conversation_id, body: str, client_message_id=None) -> DatingMessage:
        # Lock in the same order as block/unmatch: match first, then
        # conversation. A concurrent safety action therefore either commits
        # before this send (which is rejected) or after this send (which was
        # valid at the time it was accepted).
        conversation_ref = DatingConversation.objects.filter(id=conversation_id).values("match_id").first()
        if not conversation_ref:
            raise ValueError("Conversation not found.")
        match = DatingMatch.objects.select_for_update().filter(id=conversation_ref["match_id"]).first()
        if not match:
            raise ValueError("Conversation not found.")
        conversation = DatingConversation.objects.select_for_update().filter(
            id=conversation_id, match=match, active=True
        ).first()
        if not conversation:
            raise ValueError("Conversation not found.")
        if (
            not match.active
            or match.user_a.status != NexoraUser.Status.ACTIVE
            or match.user_b.status != NexoraUser.Status.ACTIVE
            or actor.id not in {match.user_a_id, match.user_b_id}
        ):
            raise ValueError("Conversation is unavailable.")
        if DatingBlock.objects.filter(
            Q(blocker_id=match.user_a_id, blocked_id=match.user_b_id)
            | Q(blocker_id=match.user_b_id, blocked_id=match.user_a_id)
        ).exists():
            raise ValueError("Messaging is unavailable.")
        normalized = body.strip()
        if not normalized:
            raise ValueError("Message body cannot be empty.")
        if client_message_id:
            message, created = DatingMessage.objects.get_or_create(
                conversation=conversation,
                sender=actor,
                client_message_id=client_message_id,
                defaults={"body": normalized},
            )
            if not created and message.body != normalized:
                raise ValueError("This message retry key was already used for different content.")
        else:
            message = DatingMessage.objects.create(conversation=conversation, sender=actor, body=normalized)
            created = True
        if created:
            payload = {"id": str(message.id), "senderId": str(message.sender_id), "body": message.body, "createdAt": message.created_at.isoformat(), "readAt": message.read_at.isoformat() if message.read_at else None}
            transaction.on_commit(lambda: broadcast_conversation_event(conversation.id, {"type": "message.created", "message": payload}))
            recipient_id = match.user_b_id if actor.id == match.user_a_id else match.user_a_id
            DatingNotificationService.create_and_dispatch(
                recipient_id=recipient_id,
                notification_type="message",
                title="New message",
                body=normalized[:500],
                data={"conversation_id": str(conversation.id), "message_id": str(message.id)},
            )
        return message

    @staticmethod
    @transaction.atomic
    def mark_read(*, actor: NexoraUser, conversation_id) -> int:
        # Match-first locking is shared with send, block, and unmatch. A read
        # receipt cannot be written after a safety action has committed.
        conversation_ref = DatingConversation.objects.filter(id=conversation_id).values("match_id").first()
        if not conversation_ref:
            raise ValueError("Conversation not found.")
        match = DatingMatch.objects.select_for_update().filter(
            id=conversation_ref["match_id"], active=True
        ).first()
        if (
            not match
            or actor.id not in {match.user_a_id, match.user_b_id}
            or match.user_a.status != NexoraUser.Status.ACTIVE
            or match.user_b.status != NexoraUser.Status.ACTIVE
        ):
            raise ValueError("Conversation not found.")
        conversation = DatingConversation.objects.select_for_update().filter(
            id=conversation_id, match=match, active=True
        ).first()
        if not conversation:
            raise ValueError("Conversation not found.")
        counterpart_id = match.user_b_id if actor.id == match.user_a_id else match.user_a_id
        if DatingBlock.objects.filter(
            Q(blocker_id=actor.id, blocked_id=counterpart_id)
            | Q(blocker_id=counterpart_id, blocked_id=actor.id)
        ).exists():
            raise ValueError("Conversation not found.")
        updated = DatingMessage.objects.filter(
            conversation=conversation, read_at__isnull=True
        ).exclude(sender=actor).update(read_at=timezone.now())
        if updated:
            transaction.on_commit(lambda: broadcast_conversation_event(conversation.id, {"type": "receipt.read", "readerId": str(actor.id)}))
        return updated

    @staticmethod
    @transaction.atomic
    def set_presence(*, actor: NexoraUser, conversation_id, device_id: str = "legacy") -> None:
        # Prevent a stale foreground heartbeat from restoring presence after
        # block/unmatch. Always lock the match before the conversation.
        conversation_ref = DatingConversation.objects.filter(id=conversation_id).values("match_id").first()
        if not conversation_ref:
            raise ValueError("Conversation not found.")
        match = DatingMatch.objects.select_for_update().filter(
            id=conversation_ref["match_id"], active=True
        ).first()
        if (
            not match
            or actor.id not in {match.user_a_id, match.user_b_id}
            or match.user_a.status != NexoraUser.Status.ACTIVE
            or match.user_b.status != NexoraUser.Status.ACTIVE
        ):
            raise ValueError("Conversation not found.")
        conversation = DatingConversation.objects.select_for_update().filter(
            id=conversation_id, match=match, active=True
        ).first()
        if not conversation:
            raise ValueError("Conversation not found.")
        counterpart_id = match.user_b_id if actor.id == match.user_a_id else match.user_a_id
        if DatingBlock.objects.filter(
            Q(blocker_id=actor.id, blocked_id=counterpart_id)
            | Q(blocker_id=counterpart_id, blocked_id=actor.id)
        ).exists():
            raise ValueError("Conversation not found.")
        if not device_id or len(device_id) > 128:
            raise ValueError("Invalid device identifier.")
        now = timezone.now()
        DatingDevicePresence.objects.update_or_create(
            user=actor, conversation=conversation, device_id=device_id,
            defaults={"active": True, "last_seen_at": now},
        )
        aggregate, _ = DatingConversationPresence.objects.get_or_create(user=actor)
        aggregate.conversation = conversation
        aggregate.active = True
        aggregate.last_seen_at = now
        aggregate.save(update_fields=["conversation", "active", "last_seen_at", "updated_at"])
        transaction.on_commit(lambda: broadcast_conversation_event(conversation.id, {"type": "presence", "userId": str(actor.id), "online": True}))

    @staticmethod
    @transaction.atomic
    def clear_presence(*, actor: NexoraUser, conversation_id, device_id: str = "legacy") -> bool:
        now = timezone.now()
        cleared = DatingDevicePresence.objects.filter(
            user=actor, conversation_id=conversation_id, device_id=device_id, active=True
        ).update(active=False, last_seen_at=now, updated_at=now)
        still_online = DatingDevicePresence.objects.filter(
            user=actor, conversation_id=conversation_id, active=True,
            last_seen_at__gte=now - timedelta(seconds=55),
        ).exists()
        DatingConversationPresence.objects.filter(
            user=actor, conversation_id=conversation_id
        ).update(active=still_online, last_seen_at=now, updated_at=now)
        # An idempotent DELETE for an unknown runtime must not emit a
        # fabricated presence transition into an arbitrary conversation group.
        if cleared:
            transaction.on_commit(lambda: broadcast_conversation_event(conversation_id, {"type": "presence", "userId": str(actor.id), "online": still_online}))
        return still_online
