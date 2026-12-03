from django.db import models
from django.utils import timezone

from apps.core.models import AuditableBaseModel
from apps.identity.models import NexoraUser


class DatingPushToken(AuditableBaseModel):
    user = models.ForeignKey(NexoraUser, on_delete=models.CASCADE, related_name="dating_push_tokens")
    token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=32)
    active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "dating_push_tokens"
        indexes = [
            models.Index(fields=("user", "active")),
        ]


class DatingPushDeliveryOutbox(AuditableBaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    notification = models.ForeignKey(
        "dating_social_professional.DatingNotification",
        on_delete=models.CASCADE,
        related_name="push_deliveries",
    )
    push_token = models.ForeignKey(
        DatingPushToken,
        on_delete=models.CASCADE,
        related_name="deliveries",
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "dating_push_delivery_outbox"
        constraints = [
            models.UniqueConstraint(
                fields=("notification", "push_token"),
                name="dating_push_delivery_notification_token_unique",
            )
        ]
        indexes = [
            models.Index(
                fields=("status", "available_at"),
                name="dating_push_delivery_queue_idx",
            )
        ]
