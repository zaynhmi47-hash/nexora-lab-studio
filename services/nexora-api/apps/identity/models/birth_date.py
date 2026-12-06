from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class IdentityBirthDateCorrectionRequest(AuditableBaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        "identity.NexoraUser",
        on_delete=models.PROTECT,
        related_name="birth_date_correction_requests",
    )
    previous_birth_date = models.DateField(null=True, blank=True)
    requested_birth_date = models.DateField()
    reason = models.TextField(max_length=1000)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    review_note = models.CharField(max_length=1000, blank=True)
    reviewer = models.ForeignKey(
        "identity.NexoraUser",
        on_delete=models.PROTECT,
        related_name="reviewed_birth_date_requests",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "identity_birth_date_correction_requests"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("user",),
                condition=Q(status="pending", deleted_at__isnull=True),
                name="identity_one_pending_birthdate_request",
            )
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="identity_birth_req_status_idx")
        ]
