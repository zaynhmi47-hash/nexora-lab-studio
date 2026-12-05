from django.db import models

from apps.core.models import AuditableBaseModel
from apps.identity.models import NexoraUser


class DatingNotificationPreference(AuditableBaseModel):
    user = models.OneToOneField(NexoraUser, on_delete=models.CASCADE, related_name="dating_notification_preferences")
    push_enabled = models.BooleanField(default=True)
    match_push_enabled = models.BooleanField(default=True)
    message_push_enabled = models.BooleanField(default=True)
    safety_push_enabled = models.BooleanField(default=True)
    date_plan_push_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "dating_notification_preferences"


class DatingConversationPresence(AuditableBaseModel):
    user = models.OneToOneField(NexoraUser, on_delete=models.CASCADE, related_name="dating_conversation_presence")
    conversation = models.ForeignKey(
        "DatingConversation",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="active_presence",
    )
    active = models.BooleanField(default=False)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "dating_conversation_presence"
        indexes = [
            models.Index(fields=("conversation", "active")),
            models.Index(fields=("user", "active")),
        ]


class DatingDevicePresence(AuditableBaseModel):
    """Conversation presence scoped to one client runtime/device session."""
    user = models.ForeignKey(
        NexoraUser, on_delete=models.CASCADE, related_name="dating_device_presence"
    )
    conversation = models.ForeignKey(
        "DatingConversation", on_delete=models.CASCADE, related_name="device_presence"
    )
    device_id = models.CharField(max_length=128)
    active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "dating_device_presence"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "conversation", "device_id"),
                name="dating_device_presence_uniq",
            )
        ]
        indexes = [
            models.Index(fields=("conversation", "user", "active")),
            models.Index(fields=("user", "active", "last_seen_at")),
        ]
