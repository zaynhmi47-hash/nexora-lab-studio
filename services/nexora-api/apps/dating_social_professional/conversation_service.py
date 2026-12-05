from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser

from .models import DatingBlock, DatingConversation, DatingConversationPresence, DatingMatch, DatingMessage
from .notifications.service import DatingNotificationService
from infrastructure.realtime.django_channels import publish_conversation_event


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
            transaction.on_commit(lambda: publish_conversation_event(
                conversation_id=conversation.id,
                event_type="message.created",
                payload={
                    "message": {
                        "id": str(message.id),
                        "senderId": str(message.sender_id),
                        "body": message.body,
                        "createdAt": message.created_at.isoformat(),
                        "readAt": None,
                        "clientMessageId": str(message.client_message_id) if message.client_message_id else None,
                    }
                },
            ))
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
        read_at = timezone.now()
        updated = DatingMessage.objects.filter(
            conversation=conversation, read_at__isnull=True
        ).exclude(sender=actor).update(read_at=read_at)
        if updated:
            transaction.on_commit(lambda: publish_conversation_event(
                conversation_id=conversation.id,
                event_type="messages.read",
                payload={"readerId": str(actor.id), "readAt": read_at.isoformat()},
            ))
        return updated

    @staticmethod
    @transaction.atomic
    def set_presence(*, actor: NexoraUser, conversation_id) -> None:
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
        presence, _ = DatingConversationPresence.objects.get_or_create(user=actor)
        presence.conversation = conversation
        presence.active = True
        presence.last_seen_at = timezone.now()
        presence.save(update_fields=["conversation", "active", "last_seen_at", "updated_at"])
        transaction.on_commit(lambda: publish_conversation_event(
            conversation_id=conversation.id,
            event_type="presence.changed",
            payload={"userId": str(actor.id), "online": True, "lastSeenAt": presence.last_seen_at.isoformat()},
        ))

    @staticmethod
    @transaction.atomic
    def clear_presence(*, actor: NexoraUser, conversation_id) -> None:
        # Cleanup is scoped to the caller; it remains safe after a terminal
        # relationship transition and cannot clear another participant.
        presence = DatingConversationPresence.objects.filter(
            user=actor, conversation_id=conversation_id, active=True
        ).first()
        if presence:
            last_seen_at = timezone.now()
            DatingConversationPresence.objects.filter(id=presence.id).update(
                active=False, last_seen_at=last_seen_at, updated_at=last_seen_at
            )
            transaction.on_commit(lambda: publish_conversation_event(
                conversation_id=conversation_id,
                event_type="presence.changed",
                payload={"userId": str(actor.id), "online": False, "lastSeenAt": last_seen_at.isoformat()},
            ))
