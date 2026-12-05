from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser

from ..models import (
    DatingBlock,
    DatingConversation,
    DatingConversationPresenceSession,
    DatingMatch,
    DatingNotification,
    DatingNotificationPreference,
    DatingPushDeliveryOutbox,
    DatingPushToken,
)


class DatingNotificationService:
    @staticmethod
    def create_and_dispatch(
        *,
        recipient_id,
        notification_type: str,
        title: str,
        body: str,
        data: dict | None = None,
    ) -> DatingNotification:
        # Persist the in-app notification and all eligible push jobs in one
        # transaction. A process crash after commit cannot lose the outbox.
        with transaction.atomic():
            notification = DatingNotification.objects.create(
                recipient_id=recipient_id,
                type=notification_type,
                title=title,
                body=body,
                data=data or {},
            )
            delivery_count = DatingNotificationService._enqueue_push_deliveries(
                notification
            )
            if delivery_count:
                transaction.on_commit(
                    lambda: DatingNotificationService._run_outbox(
                        limit=delivery_count
                    ),
                    robust=True,
                )
        return notification

    @staticmethod
    def _run_outbox(*, limit: int) -> None:
        from .worker import process_due_push_deliveries

        process_due_push_deliveries(limit=limit)

    @staticmethod
    def _enqueue_push_deliveries(notification: DatingNotification) -> int:
        if notification.recipient.status != NexoraUser.Status.ACTIVE:
            return 0

        preferences, _ = DatingNotificationPreference.objects.get_or_create(
            user_id=notification.recipient_id
        )
        enabled = {
            "match": preferences.match_push_enabled,
            "message": preferences.message_push_enabled,
            "safety": preferences.safety_push_enabled,
            "date_plan": preferences.date_plan_push_enabled,
        }.get(notification.type, False)
        if not preferences.push_enabled or not enabled:
            return 0

        if notification.type == "match":
            match_id = notification.data.get("match_id")
            match = (
                DatingMatch.objects.select_related("user_a", "user_b")
                .filter(
                    id=match_id,
                    active=True,
                    user_a__status=NexoraUser.Status.ACTIVE,
                    user_b__status=NexoraUser.Status.ACTIVE,
                )
                .first()
                if match_id
                else None
            )
            if (
                not match
                or notification.recipient_id
                not in {match.user_a_id, match.user_b_id}
            ):
                return 0
            if DatingBlock.objects.filter(
                Q(blocker_id=match.user_a_id, blocked_id=match.user_b_id)
                | Q(blocker_id=match.user_b_id, blocked_id=match.user_a_id)
            ).exists():
                return 0

        if notification.type == "message":
            conversation_id = notification.data.get("conversation_id")
            conversation = (
                DatingConversation.objects.select_related("match")
                .filter(
                    id=conversation_id,
                    active=True,
                    match__active=True,
                    match__user_a__status=NexoraUser.Status.ACTIVE,
                    match__user_b__status=NexoraUser.Status.ACTIVE,
                )
                .first()
                if conversation_id
                else None
            )
            if not conversation:
                return 0
            if DatingBlock.objects.filter(
                Q(
                    blocker_id=conversation.match.user_a_id,
                    blocked_id=conversation.match.user_b_id,
                )
                | Q(
                    blocker_id=conversation.match.user_b_id,
                    blocked_id=conversation.match.user_a_id,
                )
            ).exists():
                return 0
            if DatingConversationPresenceSession.objects.filter(
                user_id=notification.recipient_id,
                conversation_id=conversation_id,
                active=True,
                last_seen_at__gte=timezone.now() - timedelta(seconds=60),
            ).exists():
                return 0

        push_tokens = DatingPushToken.objects.filter(
            user_id=notification.recipient_id,
            active=True,
        )
        created = 0
        for push_token in push_tokens:
            _, was_created = DatingPushDeliveryOutbox.objects.get_or_create(
                notification=notification,
                push_token=push_token,
            )
            created += int(was_created)
        return created

    @staticmethod
    def dispatch(*, notification_id) -> None:
        # Kept as an idempotent entry point for existing callers and recovery.
        notification = (
            DatingNotification.objects.filter(id=notification_id)
            .select_related("recipient")
            .first()
        )
        if not notification:
            return
        with transaction.atomic():
            delivery_count = DatingNotificationService._enqueue_push_deliveries(
                notification
            )
            if delivery_count:
                transaction.on_commit(
                    lambda: DatingNotificationService._run_outbox(
                        limit=delivery_count
                    ),
                    robust=True,
                )
