from __future__ import annotations

from datetime import timedelta

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.identity.models import IdentityDevice
from infrastructure.common.types import MessagePayload, MessageRequest, MessageTarget
from infrastructure.firebase.registry import FirebaseProviderRegistry

from .security_incidents import ControlPlaneIncidentNotification, ControlPlaneIncidentPushDelivery


MAX_ATTEMPTS = 5
STALE_CLAIM_AFTER = timedelta(minutes=10)
MAX_BACKOFF_SECONDS = 6 * 60 * 60


def _safe_error_code(exc: Exception) -> str:
    cause = exc.__cause__
    name = cause.__class__.__name__ if cause is not None else exc.__class__.__name__
    return "".join(char for char in name if char.isalnum() or char == "_")[:64] or "ProviderError"


def _invalid_token_error(exc: Exception) -> bool:
    cause = exc.__cause__
    name = cause.__class__.__name__ if cause is not None else ""
    return name in {"UnregisteredError", "SenderIdMismatchError"}


def _seed_delivery_rows(*, limit: int, now):
    devices = IdentityDevice.objects.filter(
        platform=IdentityDevice.Platform.ANDROID,
        push_enabled=True,
        push_token_ciphertext__gt="",
        revoked_at__isnull=True,
        deleted_at__isnull=True,
    ).order_by("id")[:limit]
    created = 0
    remaining = limit
    for device in devices:
        if remaining <= 0:
            break
        notifications = ControlPlaneIncidentNotification.objects.filter(
            recipient_id=device.user_id
        ).exclude(
            push_deliveries__device_id=device.pk
        ).order_by("created_at", "id")[:remaining]
        for notification in notifications:
            _, was_created = ControlPlaneIncidentPushDelivery.objects.get_or_create(
                notification=notification,
                device=device,
                defaults={"status": ControlPlaneIncidentPushDelivery.Status.PENDING, "next_attempt_at": now},
            )
            if was_created:
                created += 1
                remaining -= 1
    return created
def _claim_delivery(delivery_id, *, now):
    with transaction.atomic():
        delivery = (
            ControlPlaneIncidentPushDelivery.objects.select_for_update()
            .select_related("notification", "device")
            .filter(pk=delivery_id)
            .first()
        )
        if delivery is None or delivery.status in {
            ControlPlaneIncidentPushDelivery.Status.SENT,
            ControlPlaneIncidentPushDelivery.Status.FAILED,
            ControlPlaneIncidentPushDelivery.Status.SKIPPED,
        }:
            return None
        stale_sending = (
            delivery.status == ControlPlaneIncidentPushDelivery.Status.SENDING
            and delivery.last_attempt_at is not None
            and delivery.last_attempt_at <= now - STALE_CLAIM_AFTER
        )
        if delivery.status == ControlPlaneIncidentPushDelivery.Status.SENDING and not stale_sending:
            return None
        if delivery.status != ControlPlaneIncidentPushDelivery.Status.SENDING and delivery.next_attempt_at > now:
            return None
        if delivery.attempt_count >= MAX_ATTEMPTS:
            delivery.status = ControlPlaneIncidentPushDelivery.Status.FAILED
            delivery.last_error_code = "AttemptsExhausted"
            delivery.save(update_fields=["status", "last_error_code"])
            return None
        delivery.status = ControlPlaneIncidentPushDelivery.Status.SENDING
        delivery.attempt_count += 1
        delivery.last_attempt_at = now
        delivery.last_error_code = ""
        delivery.save(update_fields=["status", "attempt_count", "last_attempt_at", "last_error_code"])
        return delivery


def _finish(delivery_id, *, status, error_code="", message_id="", now=None, next_attempt_at=None):
    values = {
        "status": status,
        "last_error_code": error_code[:64],
        "provider_message_id": message_id[:180],
    }
    if status == ControlPlaneIncidentPushDelivery.Status.SENT:
        values["sent_at"] = now or timezone.now()
        values["next_attempt_at"] = now or timezone.now()
    elif next_attempt_at is not None:
        values["next_attempt_at"] = next_attempt_at
    ControlPlaneIncidentPushDelivery.objects.filter(pk=delivery_id).update(**values)


def _send_one(delivery, *, now):
    device = delivery.device
    if (
        device is None
        or not device.push_enabled
        or device.revoked_at is not None
        or device.deleted_at is not None
        or not device.push_token_ciphertext
        or device.platform != IdentityDevice.Platform.ANDROID
    ):
        _finish(delivery.pk, status=ControlPlaneIncidentPushDelivery.Status.SKIPPED, error_code="DeviceUnavailable")
        return "skipped"

    key = getattr(settings, "NEXORA_PUSH_TOKEN_ENCRYPTION_KEY", "")
    if not key:
        _finish(delivery.pk, status=ControlPlaneIncidentPushDelivery.Status.FAILED, error_code="EncryptionNotConfigured")
        return "failed"
    try:
        token = Fernet(key.encode("ascii")).decrypt(device.push_token_ciphertext.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeEncodeError, InvalidToken):
        _finish(delivery.pk, status=ControlPlaneIncidentPushDelivery.Status.FAILED, error_code="TokenDecryptionFailed")
        return "failed"

    notification = delivery.notification
    request = MessageRequest(
        target=MessageTarget(kind="token", value=token),
        payload=MessagePayload(
            title=notification.title,
            body=notification.body,
            data={
                "type": "security_incident",
                "notificationId": str(notification.pk),
                "incidentId": str(notification.incident_id),
                "screen": "incidents",
            },
            notification_tag=f"nexora-incident-{notification.pk}",
        ),
    )
    try:
        result = FirebaseProviderRegistry().messaging().send(request)
        if not result.accepted:
            raise RuntimeError("Provider did not accept the message.")
    except Exception as exc:
        code = _safe_error_code(exc)
        if _invalid_token_error(exc):
            IdentityDevice.objects.filter(pk=device.pk).update(
                push_enabled=False,
                push_token_ciphertext="",
                push_token_hash="",
                push_token_updated_at=now,
            )
            _finish(delivery.pk, status=ControlPlaneIncidentPushDelivery.Status.FAILED, error_code="InvalidDeviceToken")
            return "failed"
        if delivery.attempt_count >= MAX_ATTEMPTS:
            _finish(delivery.pk, status=ControlPlaneIncidentPushDelivery.Status.FAILED, error_code=code)
            return "failed"
        delay = min(60 * (2 ** (delivery.attempt_count - 1)), MAX_BACKOFF_SECONDS)
        _finish(
            delivery.pk,
            status=ControlPlaneIncidentPushDelivery.Status.RETRY,
            error_code=code,
            next_attempt_at=now + timedelta(seconds=delay),
        )
        return "retry"

    _finish(
        delivery.pk,
        status=ControlPlaneIncidentPushDelivery.Status.SENT,
        message_id=result.provider_message_id or "",
        now=now,
    )
    return "sent"


def process_incident_push_deliveries(*, limit=100, now=None):
    """Seed and send a bounded batch. Delivery is at-least-once across process crashes."""
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    current = now or timezone.now()
    seeded = _seed_delivery_rows(limit=limit, now=current)
    eligible = ControlPlaneIncidentPushDelivery.objects.filter(
        status__in=(
            ControlPlaneIncidentPushDelivery.Status.PENDING,
            ControlPlaneIncidentPushDelivery.Status.RETRY,
        ),
        next_attempt_at__lte=current,
    ).order_by("next_attempt_at", "created_at")[:limit]
    stale = ControlPlaneIncidentPushDelivery.objects.filter(
        status=ControlPlaneIncidentPushDelivery.Status.SENDING,
        last_attempt_at__lte=current - STALE_CLAIM_AFTER,
    ).order_by("last_attempt_at")[:max(0, limit - eligible.count())]
    ids = list(eligible.values_list("pk", flat=True)) + list(stale.values_list("pk", flat=True))
    counts = {"sent": 0, "retry": 0, "failed": 0, "skipped": 0, "busy": 0}
    for delivery_id in ids[:limit]:
        delivery = _claim_delivery(delivery_id, now=current)
        if delivery is None:
            counts["busy"] += 1
            continue
        outcome = _send_one(delivery, now=current)
        counts[outcome] += 1
    counts["seeded"] = seeded
    return counts
