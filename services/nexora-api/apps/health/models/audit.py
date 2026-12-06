from django.db import models

from apps.core.models import TimestampedModel, UUIDModel


class ImmutableAuditQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError("Health access audit events are immutable.")

    def delete(self):
        raise ValueError("Health access audit events cannot be deleted.")


class HealthAccessAuditEvent(UUIDModel, TimestampedModel):
    """Append-only record of health-profile access and health-data activity."""

    class Action(models.TextChoices):
        ACCESS_GRANTED = "access.granted", "Access granted"
        ACCESS_LISTED = "access.listed", "Access grants listed"
        ACCESS_REVOKED = "access.revoked", "Access revoked"
        PROFILE_READ = "profile.read", "Profile read"
        PROFILE_CREATED = "profile.created", "Profile created"
        RECORD_READ = "record.read", "Medical record read"
        RECORD_CREATED = "record.created", "Medical record created"
        RECORD_UPDATED = "record.updated", "Medical record updated"
        VITAL_READ = "vital.read", "Vital measurement read"
        VITAL_CREATED = "vital.created", "Vital measurement created"
        MEDICATION_READ = "medication.read", "Medication read"
        MEDICATION_CREATED = "medication.created", "Medication created"
        MEDICATION_UPDATED = "medication.updated", "Medication updated"
        DOSE_READ = "dose.read", "Medication dose log read"
        DOSE_LOGGED = "dose.logged", "Medication dose logged"
        ATTACHMENT_UPLOADED = "attachment.uploaded", "Medical attachment uploaded"
        ATTACHMENT_DELETED = "attachment.deleted", "Medical attachment deletion requested"
        ATTACHMENT_LISTED = "attachment.listed", "Medical attachment metadata listed"
        ATTACHMENT_READ = "attachment.read", "Medical attachment downloaded"
        ATTACHMENT_SCAN_CLEAN = "attachment.scan_clean", "Medical attachment scan clean"
        ATTACHMENT_QUARANTINED = "attachment.quarantined", "Medical attachment quarantined"

    objects = ImmutableAuditQuerySet.as_manager()

    profile = models.ForeignKey("health.HealthProfile", on_delete=models.PROTECT, related_name="access_audit_events")
    actor = models.ForeignKey("identity.NexoraUser", null=True, blank=True, on_delete=models.PROTECT, related_name="health_access_audit_actions")
    actor_kind = models.CharField(max_length=12, choices=[("user", "User"), ("system", "System")], default="user")
    actor_label = models.CharField(max_length=80, blank=True)
    subject = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="health_access_audit_subject_events")
    grantee = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="health_access_audit_grantee_events")
    action = models.CharField(max_length=24, choices=Action.choices)
    purpose = models.CharField(max_length=80)
    scopes = models.JSONField(default=list)
    policy_version = models.CharField(max_length=32)
    correlation_id = models.CharField(max_length=128, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "health_access_audit_events"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("profile", "created_at"), name="health_audit_profile_time_idx"),
            models.Index(fields=("actor", "created_at"), name="health_audit_actor_time_idx"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Health access audit events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Health access audit events cannot be deleted.")
