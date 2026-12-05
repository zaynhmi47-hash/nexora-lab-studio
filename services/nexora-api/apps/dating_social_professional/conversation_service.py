from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta

from apps.identity.models import NexoraUser

from .models import DatingBlock, DatingConversation, DatingConversationPresence, DatingDevicePresence, DatingMatch, DatingMessage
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
        conversation, _ = DatingConversation.objects.get_or_create(match=match, defaults={"active": True})
        if not conversation.active:
            conversation.active = True
            conversation.save(update_fields=["active", "updated_at"])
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
        return DatingMessage.objects.filter(
            conversation=conversation, read_at__isnull=True
        ).exclude(sender=actor).update(read_at=timezone.now())

    @staticmethod
    @transaction.atomic
    def set_presence(*, actor: NexoraUser, conversation_id, device_id: str = "legacy") -> None:
        # Device leases are independent; the legacy row remains an aggregate
        # for existing notification consumers during the API transition.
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

    @staticmethod
    @transaction.atomic
    def clear_presence(*, actor: NexoraUser, conversation_id, device_id: str = "legacy") -> bool:
        now = timezone.now()
        DatingDevicePresence.objects.filter(
            user=actor, conversation_id=conversation_id, device_id=device_id, active=True
        ).update(active=False, last_seen_at=now, updated_at=now)
        still_online = DatingDevicePresence.objects.filter(
            user=actor, conversation_id=conversation_id, active=True,
            last_seen_at__gte=now - timedelta(seconds=55),
        ).exists()
        DatingConversationPresence.objects.filter(
            user=actor, conversation_id=conversation_id
        ).update(active=still_online, last_seen_at=now, updated_at=now)
        return still_online
