from django.db import models

from apps.core.models import AuditableBaseModel


class MedicalRecordAttachment(AuditableBaseModel):
    """Private object metadata; storage keys are never exposed to clients."""

    class ScanStatus(models.TextChoices):
        PENDING = "pending", "Pending scan"
        SCANNING = "scanning", "Scanning"
        CLEAN = "clean", "Clean"
        QUARANTINED = "quarantined", "Quarantined"

    record = models.ForeignKey(
        "health.MedicalRecord",
        on_delete=models.PROTECT,
        related_name="attachments",
    )
    profile = models.ForeignKey(
        "health.HealthProfile",
        on_delete=models.PROTECT,
        related_name="medical_attachments",
    )
    uploaded_by = models.ForeignKey(
        "identity.NexoraUser",
        on_delete=models.PROTECT,
        related_name="health_attachments_uploaded",
    )
    original_filename = models.CharField(max_length=180)
    content_type = models.CharField(max_length=80)
    size_bytes = models.PositiveBigIntegerField()
    checksum_sha256 = models.CharField(max_length=64)
    storage_namespace = models.CharField(max_length=64, default="health-private")
    storage_key = models.CharField(max_length=512, unique=True)
    scan_status = models.CharField(
        max_length=16,
        choices=ScanStatus.choices,
        default=ScanStatus.PENDING,
        db_index=True,
    )
    scan_started_at = models.DateTimeField(null=True, blank=True)
    scan_attempts = models.PositiveSmallIntegerField(default=0)
    scan_claim_token = models.UUIDField(null=True, blank=True, editable=False)
    scan_last_error = models.CharField(max_length=240, blank=True)
    scan_next_attempt_at = models.DateTimeField(null=True, blank=True, db_index=True)
    scanned_at = models.DateTimeField(null=True, blank=True)
    scanner_name = models.CharField(max_length=80, blank=True)
    scan_result_code = models.CharField(max_length=80, blank=True)
    storage_deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    storage_delete_attempts = models.PositiveSmallIntegerField(default=0)
    storage_delete_last_error = models.CharField(max_length=240, blank=True)

    class Meta:
        db_table = "health_medical_record_attachments"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("profile", "record", "scan_status"), name="health_attach_record_scan_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(size_bytes__gt=0), name="health_attach_size_positive"),
        ]

    def __str__(self):
        return self.original_filename
