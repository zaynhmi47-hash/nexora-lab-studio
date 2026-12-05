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


class DatingConversationPresenceSession(AuditableBaseModel):
    """Presence lease scoped to one authenticated app installation/session."""

    user = models.ForeignKey(
        NexoraUser,
        on_delete=models.CASCADE,
        related_name="dating_conversation_presence_sessions",
    )
    session_id = models.UUIDField()
    conversation = models.ForeignKey(
        "DatingConversation",
        on_delete=models.CASCADE,
        related_name="presence_sessions",
    )
    active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField()

    class Meta:
        db_table = "dating_conversation_presence_sessions"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "session_id"),
                name="dating_presence_user_session_uniq",
            ),
        ]
        indexes = [
            models.Index(fields=("conversation", "active", "last_seen_at"), name="dating_presence_sess_conv_idx"),
            models.Index(fields=("user", "active", "last_seen_at"), name="dating_presence_sess_user_idx"),
        ]
