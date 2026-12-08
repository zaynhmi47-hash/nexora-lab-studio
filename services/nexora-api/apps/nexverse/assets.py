from __future__ import annotations

from django.db import models

from apps.core.models import AuditableBaseModel


class NexverseUploadSession(AuditableBaseModel):
    class AssetType(models.TextChoices):
        MANUSCRIPT = "manuscript", "Manuscript"
        COVER = "cover", "Cover"
        ATTACHMENT = "attachment", "Attachment"

    class MalwareScanStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        SCANNING = "scanning", "Scanning"
        CLEAN = "clean", "Clean"
        INFECTED = "infected", "Infected"
        LEGACY_UNSCANNED = "legacy_unscanned", "Legacy asset awaiting scan"

    class Status(models.TextChoices):
        CREATED = "created", "Created"
        VERIFYING = "verifying", "Verifying upload"
        UPLOADED = "uploaded", "Uploaded"
        EXPIRED = "expired", "Expired"
        REJECTED = "rejected", "Rejected"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Processing failed"

    work = models.ForeignKey(
        "nexverse.NexverseWork",
        on_delete=models.CASCADE,
        related_name="upload_sessions",
    )
    owner = models.ForeignKey(
        "identity.NexoraUser",
        on_delete=models.PROTECT,
        related_name="nexverse_upload_sessions",
    )
    asset_type = models.CharField(max_length=16, choices=AssetType.choices)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=127)
    expected_size_bytes = models.PositiveBigIntegerField()
    storage_path = models.CharField(max_length=512, unique=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CREATED, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    uploaded_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_md5 = models.CharField(max_length=64, blank=True)
    expected_sha256 = models.CharField(max_length=64, blank=True)
    completion_verification_token = models.UUIDField(null=True, blank=True, editable=False)
    completion_verification_started_at = models.DateTimeField(null=True, blank=True, editable=False)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    malware_scan_status = models.CharField(max_length=24, choices=MalwareScanStatus.choices, default=MalwareScanStatus.PENDING, db_index=True)
    malware_scanned_at = models.DateTimeField(null=True, blank=True)
    malware_scan_engine = models.CharField(max_length=32, blank=True)
    is_published_source = models.BooleanField(default=False, db_index=True)
    processing_metadata = models.JSONField(default=dict, blank=True)
    processing_error = models.CharField(max_length=500, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    # Provider session URIs are bearer credentials. Store ciphertext only; never
    # serialize these fields in API payloads or include them in diagnostic logs.
    resumable_session_uri_encrypted = models.TextField(blank=True)
    resumable_offset_bytes = models.PositiveBigIntegerField(default=0)
    resumable_session_created_at = models.DateTimeField(null=True, blank=True)
    resumable_chunk_size_bytes = models.PositiveIntegerField(default=5242880)

    class Meta:
        db_table = "nexverse_upload_sessions"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("owner", "status"), name="nex_upload_owner_status_idx"),
            models.Index(fields=("work", "asset_type"), name="nex_upload_work_type_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.asset_type}:{self.original_filename}"
