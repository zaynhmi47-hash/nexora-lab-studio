from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.identity.models import NexoraUser

from ..models import (
    DatingBlock,
    DatingConversation,
    DatingConversationPresenceSession,
    DatingDatePlan,
    DatingDatePlanReminder,
    DatingMatch,
    DatingNotificationPreference,
    DatingPushDeliveryOutbox,
)
from .expo import ExpoPushProvider
from .ports import PushMessage


def _delivery_is_still_eligible(delivery):
    """Re-check consent and date-plan state immediately before contacting Expo."""
    notification = delivery.notification
    recipient = notification.recipient
    if recipient.status != NexoraUser.Status.ACTIVE or not delivery.push_token.active:
        return False

    preferences = DatingNotificationPreference.objects.filter(
        user_id=recipient.id
    ).first()
    if preferences:
        category_enabled = {
            "match": preferences.match_push_enabled,
            "message": preferences.message_push_enabled,
            "safety": preferences.safety_push_enabled,
            "date_plan": preferences.date_plan_push_enabled,
        }.get(notification.type, False)
        if not preferences.push_enabled or not category_enabled:
            return False

    if notification.type == "match":
        match_id = notification.data.get("match_id")
        match = (
            DatingMatch.objects.filter(pk=match_id, active=True)
            .first()
            if match_id
            else None
        )
        if (
            not match
            or recipient.id not in {match.user_a_id, match.user_b_id}
            or match.user_a.status != NexoraUser.Status.ACTIVE
            or match.user_b.status != NexoraUser.Status.ACTIVE
        ):
            return False
        if DatingBlock.objects.filter(
            Q(blocker_id=match.user_a_id, blocked_id=match.user_b_id)
            | Q(blocker_id=match.user_b_id, blocked_id=match.user_a_id)
        ).exists():
            return False

    if notification.type == "message":
        conversation_id = notification.data.get("conversation_id")
        conversation = (
            DatingConversation.objects.select_related("match").filter(
                pk=conversation_id,
                active=True,
                match__active=True,
                match__user_a__status=NexoraUser.Status.ACTIVE,
                match__user_b__status=NexoraUser.Status.ACTIVE,
            ).first()
            if conversation_id
            else None
        )
        if (
            not conversation
            or recipient.id
            not in {conversation.match.user_a_id, conversation.match.user_b_id}
        ):
            return False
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
            return False
        if DatingConversationPresenceSession.objects.filter(
            user_id=recipient.id,
            conversation_id=conversation.id,
            active=True,
            last_seen_at__gte=timezone.now() - timedelta(seconds=60),
        ).exists():
            return False

    if notification.type == "date_plan":
        plan_id = notification.data.get("date_plan_id")
        if plan_id:
            plan = DatingDatePlan.objects.select_related("match").filter(
                pk=plan_id
            ).first()
            if (
                not plan
                or plan.status != DatingDatePlan.Status.ACCEPTED
                or not plan.match.active
            ):
                return False
            if DatingBlock.objects.filter(
                Q(blocker_id=plan.match.user_a_id, blocked_id=plan.match.user_b_id)
                | Q(blocker_id=plan.match.user_b_id, blocked_id=plan.match.user_a_id)
            ).exists():
                return False

            reminder_id = notification.data.get("date_plan_reminder_id")
            if reminder_id:
                reminder = DatingDatePlanReminder.objects.filter(
                    pk=reminder_id, date_plan=plan
                ).first()
                if (
                    not reminder
                    or reminder.status != DatingDatePlanReminder.Status.SENT
                    or reminder.schedule_version != plan.reminder_version
                ):
                    return False

    return True


def process_due_push_deliveries(*, limit=50, max_attempts=8, provider=None):
    """Deliver durable push outbox entries; provider calls happen outside DB locks."""
    limit = max(1, min(int(limit), 500))
    max_attempts = max(1, min(int(max_attempts), 20))
    provider = provider or ExpoPushProvider()
    processed = 0

    for _ in range(limit):
        now = timezone.now()
        candidate = (
            DatingPushDeliveryOutbox.objects.filter(
                Q(
                    status=DatingPushDeliveryOutbox.Status.PENDING,
                    available_at__lte=now,
                )
                | Q(
                    status=DatingPushDeliveryOutbox.Status.PROCESSING,
                    locked_at__lt=now - timedelta(minutes=5),
                ),
                deleted_at__isnull=True,
            )
            .order_by("available_at", "created_at")
            .values_list("id", flat=True)
            .first()
        )
        if candidate is None:
            break

        with transaction.atomic():
            delivery = (
                DatingPushDeliveryOutbox.objects.select_for_update(skip_locked=True)
                .select_related("notification", "notification__recipient", "push_token")
                .filter(pk=candidate, deleted_at__isnull=True)
                .first()
            )
            if delivery is None:
                continue
            now = timezone.now()
            due = (
                delivery.status == DatingPushDeliveryOutbox.Status.PENDING
                and delivery.available_at <= now
            ) or (
                delivery.status == DatingPushDeliveryOutbox.Status.PROCESSING
                and delivery.locked_at is not None
                and delivery.locked_at < now - timedelta(minutes=5)
            )
            if not due:
                continue
            delivery.status = DatingPushDeliveryOutbox.Status.PROCESSING
            delivery.locked_at = now
            delivery.attempts += 1
            delivery.save(update_fields=("status", "locked_at", "attempts", "updated_at"))
            delivery_id = delivery.id
            token_value = delivery.push_token.token
            notification = delivery.notification
            token_active = delivery.push_token.active
            recipient_active = delivery.notification.recipient.status == NexoraUser.Status.ACTIVE

        result = None
        error = ""
        invalid_token = False
        delivery_eligible = (
            token_active
            and recipient_active
            and _delivery_is_still_eligible(delivery)
        )
        if delivery_eligible:
            try:
                results = provider.send(
                    [
                        PushMessage(
                            token=token_value,
                            title=notification.title,
                            body=notification.body,
                            data={
                                "notificationId": str(notification.id),
                                "deliveryId": str(delivery_id),
                                "type": notification.type,
                                **notification.data,
                            },
                        )
                    ]
                )
                result = results[0] if results else None
                if result is None:
                    error = "Push provider returned no delivery result."
                invalid_token = bool(result and result.invalid_token)
                if result is not None and not result.accepted and not invalid_token:
                    error = "Push provider did not accept the delivery."
            except Exception as exc:
                error = str(exc)[:500]
        else:
            error = "Recipient or push token is inactive."

        with transaction.atomic():
            delivery = DatingPushDeliveryOutbox.objects.select_for_update().filter(
                pk=delivery_id,
                status=DatingPushDeliveryOutbox.Status.PROCESSING,
            ).first()
            if delivery is None:
                continue
            if result is not None and result.accepted:
                delivery.status = DatingPushDeliveryOutbox.Status.SENT
                delivery.sent_at = timezone.now()
                delivery.last_error = ""
            elif invalid_token:
                delivery.status = DatingPushDeliveryOutbox.Status.CANCELLED
                delivery.last_error = "Expo reports DeviceNotRegistered."
                delivery.push_token.active = False
                delivery.push_token.save(update_fields=("active", "updated_at"))
            elif delivery.attempts >= max_attempts:
                delivery.status = DatingPushDeliveryOutbox.Status.FAILED
                delivery.last_error = error or "Push delivery failed."
            elif not delivery_eligible:
                delivery.status = DatingPushDeliveryOutbox.Status.CANCELLED
                delivery.last_error = error
            else:
                delivery.status = DatingPushDeliveryOutbox.Status.PENDING
                delivery.last_error = error or "Push provider did not accept the delivery."
                delivery.available_at = timezone.now() + timedelta(
                    seconds=min(3600, 30 * (2 ** (delivery.attempts - 1)))
                )
            delivery.locked_at = None
            delivery.save(
                update_fields=(
                    "status",
                    "sent_at",
                    "last_error",
                    "available_at",
                    "locked_at",
                    "updated_at",
                )
            )
        processed += 1

    return processed
