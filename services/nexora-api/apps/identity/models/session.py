from django.db import models

from apps.core.models import AuditableBaseModel


class IdentitySession(AuditableBaseModel):
    user = models.ForeignKey("identity.NexoraUser", on_delete=models.CASCADE, related_name="sessions")
    provider = models.CharField(max_length=64)
    provider_subject = models.CharField(max_length=255)
    auth_time = models.PositiveBigIntegerField()
    device = models.ForeignKey(
        "identity.IdentityDevice", on_delete=models.SET_NULL,
        related_name="sessions", null=True, blank=True,
    )
    last_seen_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "identity_sessions"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "provider", "auth_time", "device"),
                name="identity_session_auth_device_unique",
            )
        ]
        indexes = [
            models.Index(fields=("user", "last_seen_at"), name="identity_session_user_seen_idx"),
            models.Index(fields=("expires_at", "revoked_at"), name="identity_session_expiry_idx"),
        ]
