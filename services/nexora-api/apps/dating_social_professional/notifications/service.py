from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser

from ..models import DatingBlock, DatingConversation, DatingConversationPresence, DatingMatch, DatingNotification, DatingNotificationPreference, DatingPushToken
from .expo import ExpoPushProvider
from .ports import PushMessage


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
        notification = DatingNotification.objects.create(
            recipient_id=recipient_id,
            type=notification_type,
            title=title,
            body=body,
            data=data or {},
        )
        transaction.on_commit(
            lambda: DatingNotificationService.dispatch(notification_id=notification.id),
            robust=True,
        )
        return notification

    @staticmethod
    def dispatch(*, notification_id) -> None:
        notification = DatingNotification.objects.filter(id=notification_id).select_related("recipient").first()
        if not notification or notification.recipient.status != NexoraUser.Status.ACTIVE:
            return

        preferences, _ = DatingNotificationPreference.objects.get_or_create(user_id=notification.recipient_id)
        enabled = {
            "match": preferences.match_push_enabled,
            "message": preferences.message_push_enabled,
            "safety": preferences.safety_push_enabled,
            "date_plan": preferences.date_plan_push_enabled,
        }.get(notification.type, False)
        if not preferences.push_enabled or not enabled:
            return

        if notification.type == "match":
            match_id = notification.data.get("match_id")
            match = DatingMatch.objects.select_related("user_a", "user_b").filter(
                id=match_id,
                active=True,
                user_a__status=NexoraUser.Status.ACTIVE,
                user_b__status=NexoraUser.Status.ACTIVE,
            ).first() if match_id else None
            if not match or notification.recipient_id not in {match.user_a_id, match.user_b_id}:
                return
            if DatingBlock.objects.filter(
                Q(blocker_id=match.user_a_id, blocked_id=match.user_b_id)
                | Q(blocker_id=match.user_b_id, blocked_id=match.user_a_id)
            ).exists():
                return

        if notification.type == "message":
            conversation_id = notification.data.get("conversation_id")
            conversation = DatingConversation.objects.select_related("match").filter(
                id=conversation_id,
                active=True,
                match__active=True,
                match__user_a__status=NexoraUser.Status.ACTIVE,
                match__user_b__status=NexoraUser.Status.ACTIVE,
            ).first() if conversation_id else None
            if not conversation:
                return
            if DatingBlock.objects.filter(
                Q(blocker_id=conversation.match.user_a_id, blocked_id=conversation.match.user_b_id)
                | Q(blocker_id=conversation.match.user_b_id, blocked_id=conversation.match.user_a_id)
            ).exists():
                return
            if DatingConversationPresence.objects.filter(
                user_id=notification.recipient_id,
                conversation_id=conversation_id,
                active=True,
                last_seen_at__gte=timezone.now() - timedelta(seconds=60),
            ).exists():
                return

        tokens = list(
            DatingPushToken.objects.filter(
                user_id=notification.recipient_id,
                active=True,
            ).values_list("token", flat=True)
        )
        if not tokens:
            return

        provider = ExpoPushProvider()
        results = provider.send(
            [
                PushMessage(
                    token=token,
                    title=notification.title,
                    body=notification.body,
                    data={
                        "notificationId": str(notification.id),
                        "type": notification.type,
                        **notification.data,
                    },
                )
                for token in tokens
            ]
        )
        invalid_tokens = [result.token for result in results if result.invalid_token]
        if invalid_tokens:
            DatingPushToken.objects.filter(token__in=invalid_tokens).update(active=False)
