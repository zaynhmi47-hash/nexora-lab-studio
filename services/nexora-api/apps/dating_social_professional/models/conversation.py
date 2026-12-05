from django.db import models

from apps.core.models import AuditableBaseModel
from apps.identity.models import NexoraUser
from .match import DatingMatch


class DatingConversation(AuditableBaseModel):
    match = models.ForeignKey(DatingMatch, on_delete=models.PROTECT, related_name="conversations", db_index=True)
    active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "dating_conversations"
        constraints = [
            models.UniqueConstraint(
                fields=("match",),
                condition=models.Q(active=True),
                name="dating_one_active_conversation_per_match",
            )
        ]


class DatingMessage(AuditableBaseModel):
    conversation = models.ForeignKey(DatingConversation, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(NexoraUser, on_delete=models.PROTECT, related_name="dating_messages")
    body = models.TextField(max_length=5000)
    client_message_id = models.UUIDField(null=True, blank=True, editable=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "dating_messages"
        constraints = [models.UniqueConstraint(fields=("conversation", "sender", "client_message_id"), condition=models.Q(client_message_id__isnull=False), name="dating_msg_client_key_uniq")]
        indexes = [models.Index(fields=("conversation", "created_at")), models.Index(fields=("conversation", "read_at"))]
