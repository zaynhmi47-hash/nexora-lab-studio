from django.db import models

from apps.core.models import TimestampedModel, UUIDModel


class ImmutableRevisionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError("Medical record revisions are immutable.")

    def delete(self):
        raise ValueError("Medical record revisions cannot be deleted.")


class MedicalRecordRevision(UUIDModel, TimestampedModel):
    """Immutable snapshot captured immediately before a medical record correction."""

    record = models.ForeignKey(
        "health.MedicalRecord", on_delete=models.PROTECT, related_name="revisions",
    )
    revision_number = models.PositiveIntegerField()
    snapshot = models.JSONField()
    change_reason = models.CharField(max_length=500, blank=True)
    changed_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT, related_name="health_record_revisions",
    )

    objects = ImmutableRevisionQuerySet.as_manager()

    class Meta:
        db_table = "health_medical_record_revisions"
        ordering = ("-revision_number",)
        constraints = [
            models.UniqueConstraint(
                fields=("record", "revision_number"),
                name="health_record_revision_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("record", "created_at"), name="health_record_revision_time_idx"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Medical record revisions are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Medical record revisions cannot be deleted.")
