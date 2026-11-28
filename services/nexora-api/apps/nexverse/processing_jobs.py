from django.db import models
from django.utils import timezone

from apps.core.models import AuditableBaseModel


class NexverseAssetProcessingJob(AuditableBaseModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    session = models.OneToOneField(
        "nexverse.NexverseUploadSession",
        on_delete=models.CASCADE,
        related_name="processing_job",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    claim_token = models.UUIDField(null=True, blank=True, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "nexverse_asset_processing_jobs"
        indexes = [
            models.Index(fields=("status", "available_at"), name="nex_asset_job_queue_idx"),
        ]

    def __str__(self) -> str:
        return f"Asset processing for {self.session_id} ({self.status})"



class NexverseManuscriptExtractionJob(AuditableBaseModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    session = models.OneToOneField(
        "nexverse.NexverseUploadSession",
        on_delete=models.CASCADE,
        related_name="manuscript_extraction_job",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    claim_token = models.UUIDField(null=True, blank=True, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    result_storage_key = models.CharField(max_length=512, blank=True)
    result_bytes = models.PositiveBigIntegerField(default=0)
    result_sha256 = models.CharField(max_length=64, blank=True)
    result_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_error = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "nexverse_manuscript_extraction_jobs"
        indexes = [
            models.Index(fields=("status", "available_at"), name="nex_manuscript_queue_idx"),
        ]

    def __str__(self) -> str:
        return f"Manuscript extraction for {self.session_id} ({self.status})"
