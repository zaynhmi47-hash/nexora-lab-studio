from __future__ import annotations

import hashlib
import re
from pathlib import PurePath
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.core.context import get_request_context
from apps.health.models import HealthAccessAuditEvent, HealthProfile, MedicalRecord, MedicalRecordAttachment
from apps.health.services.access import can_access_profile
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.storage.ports.object_storage import UploadRequest


MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
}


def _audit(*, actor, profile, action, attachment, actor_kind="user", actor_label=""):
    context = get_request_context()
    HealthAccessAuditEvent.objects.create(
        profile=profile,
        actor=actor,
        actor_kind=actor_kind,
        actor_label=actor_label[:80],
        subject=profile.owner,
        grantee=actor or profile.owner,
        action=action,
        purpose="medical_record_attachment_management",
        scopes=(
            ["records.write"] if action in {
                HealthAccessAuditEvent.Action.ATTACHMENT_UPLOADED,
                HealthAccessAuditEvent.Action.ATTACHMENT_DELETED,
            }
            else ["records.security_scan"] if action in {
                HealthAccessAuditEvent.Action.ATTACHMENT_SCAN_CLEAN,
                HealthAccessAuditEvent.Action.ATTACHMENT_QUARANTINED,
            }
            else ["records.read"]
        ),
        policy_version="health-attachment-policy-v1",
        correlation_id=context.correlation_id or "",
        details={
            "resource": "medical_record_attachment",
            "resource_id": str(attachment.pk),
            "record_id": str(attachment.record_id),
            "size_bytes": attachment.size_bytes,
        },
    )


def _safe_filename(value: str) -> str:
    name = PurePath(value.replace("\\", "/")).name.strip()
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name)[:180].strip(".-")
    if not name:
        raise ValidationError({"file": "A valid filename is required."})
    return name


def _validated_content(uploaded_file):
    filename = _safe_filename(uploaded_file.name)
    extension = PurePath(filename).suffix.lower()
    rule = ALLOWED_TYPES.get(extension)
    if rule is None:
        raise ValidationError({"file": "Only PDF, JPEG and PNG documents are accepted."})
    expected_type, signature = rule
    if uploaded_file.content_type != expected_type:
        raise ValidationError({"file": "File content type does not match the allowed extension."})
    if uploaded_file.size < 1 or uploaded_file.size > MAX_ATTACHMENT_BYTES:
        raise ValidationError({"file": "File size must be between 1 byte and 15 MB."})
    content = uploaded_file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(content) != uploaded_file.size or len(content) > MAX_ATTACHMENT_BYTES:
        raise ValidationError({"file": "Uploaded file size is invalid."})
    if not content.startswith(signature):
        raise ValidationError({"file": "File signature does not match the declared document type."})
    return filename, expected_type, content


@transaction.atomic
def create_medical_attachment(*, actor, record: MedicalRecord, uploaded_file):
    if not can_access_profile(actor=actor, profile=record.profile, scope="records.write"):
        raise PermissionDenied("Explicit records.write access is required.")
    filename, content_type, content = _validated_content(uploaded_file)
    attachment_id = uuid4()
    storage_namespace = "health-private"
    storage_key = f"profiles/{record.profile_id}/records/{record.pk}/{attachment_id}"
    reference = ObjectReference(namespace=storage_namespace, key=storage_key)
    provider = FirebaseProviderRegistry().storage()
    provider.upload(UploadRequest(reference=reference, content=content, content_type=content_type))
    try:
        attachment = MedicalRecordAttachment.objects.create(
            id=attachment_id,
            record=record,
            profile=record.profile,
            uploaded_by=actor,
            original_filename=filename,
            content_type=content_type,
            size_bytes=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            storage_namespace=storage_namespace,
            storage_key=storage_key,
            scan_status=MedicalRecordAttachment.ScanStatus.PENDING,
        )
        _audit(
            actor=actor,
            profile=record.profile,
            action=HealthAccessAuditEvent.Action.ATTACHMENT_UPLOADED,
            attachment=attachment,
        )
    except Exception:
        provider.delete(reference)
        raise
    return attachment


def get_accessible_attachment(*, actor, profile_id, attachment_id, scope="records.read"):
    attachment = MedicalRecordAttachment.objects.select_related(
        "profile", "record", "uploaded_by",
    ).filter(
        pk=attachment_id,
        profile_id=profile_id,
        deleted_at__isnull=True,
        profile__deleted_at__isnull=True,
        profile__status=HealthProfile.Status.ACTIVE,
        record__deleted_at__isnull=True,
    ).first()
    if attachment is None or not can_access_profile(actor=actor, profile=attachment.profile, scope=scope):
        from rest_framework.exceptions import NotFound
        raise NotFound("Medical attachment is not available.")
    return attachment


def list_record_attachments(*, actor, record: MedicalRecord):
    if not can_access_profile(actor=actor, profile=record.profile, scope="records.read"):
        from rest_framework.exceptions import NotFound
        raise NotFound("Medical record is not available.")
    attachments = MedicalRecordAttachment.objects.filter(
        record=record,
        profile=record.profile,
        deleted_at__isnull=True,
    ).order_by("-created_at")
    context = get_request_context()
    HealthAccessAuditEvent.objects.create(
        profile=record.profile,
        actor=actor,
        subject=record.profile.owner,
        grantee=actor,
        action=HealthAccessAuditEvent.Action.ATTACHMENT_LISTED,
        purpose="medical_record_attachment_management",
        scopes=["records.read"],
        policy_version="health-attachment-policy-v1",
        correlation_id=context.correlation_id or "",
        details={"resource": "medical_record_attachment_collection", "record_id": str(record.pk), "count": attachments.count()},
    )
    return attachments


class AttachmentIntegrityError(Exception):
    """Stored object no longer matches the immutable upload metadata."""


def _quarantine_integrity_failure(*, attachment):
    with transaction.atomic():
        locked = MedicalRecordAttachment.objects.select_for_update().filter(
            pk=attachment.pk,
            scan_status=MedicalRecordAttachment.ScanStatus.CLEAN,
            deleted_at__isnull=True,
        ).select_related("profile").first()
        if locked is None:
            return
        locked.scan_status = MedicalRecordAttachment.ScanStatus.QUARANTINED
        locked.scanned_at = timezone.now()
        locked.scanner_name = "integrity-check"
        locked.scan_result_code = "DOWNLOAD_INTEGRITY_MISMATCH"
        locked.save(update_fields=("scan_status", "scanned_at", "scanner_name", "scan_result_code", "updated_at"))
        _audit(
            actor=None,
            actor_kind="system",
            actor_label="integrity-check",
            profile=locked.profile,
            action=HealthAccessAuditEvent.Action.ATTACHMENT_QUARANTINED,
            attachment=locked,
        )


def download_medical_attachment(*, actor, attachment: MedicalRecordAttachment) -> bytes:
    if attachment.scan_status != MedicalRecordAttachment.ScanStatus.CLEAN:
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied("Attachment is not available until security scanning is complete.")
    provider = FirebaseProviderRegistry().storage()
    content = provider.download(ObjectReference(
        namespace=attachment.storage_namespace,
        key=attachment.storage_key,
    ))
    if len(content) != attachment.size_bytes or hashlib.sha256(content).hexdigest() != attachment.checksum_sha256:
        _quarantine_integrity_failure(attachment=attachment)
        raise AttachmentIntegrityError("Stored document failed integrity verification and was quarantined.")
    _audit(
        actor=actor,
        profile=attachment.profile,
        action=HealthAccessAuditEvent.Action.ATTACHMENT_READ,
        attachment=attachment,
    )
    return content


@transaction.atomic
def complete_attachment_scan(*, attachment_id, claim_token, scanner_name, clean, result_code=""):
    """Worker-only hook: call after a trusted malware scanner has completed."""
    attachment = MedicalRecordAttachment.objects.select_for_update().filter(
        pk=attachment_id,
        deleted_at__isnull=True,
        scan_status=MedicalRecordAttachment.ScanStatus.SCANNING,
        scan_claim_token=claim_token,
    ).select_related("profile", "record").first()
    if attachment is None:
        return None
    attachment.scan_status = (
        MedicalRecordAttachment.ScanStatus.CLEAN if clean
        else MedicalRecordAttachment.ScanStatus.QUARANTINED
    )
    attachment.scanned_at = timezone.now()
    attachment.scan_started_at = None
    attachment.scan_claim_token = None
    attachment.scan_last_error = ""
    attachment.scan_next_attempt_at = None
    attachment.scanner_name = scanner_name[:80]
    attachment.scan_result_code = result_code[:80]
    attachment.save(update_fields=(
        "scan_status", "scanned_at", "scan_started_at", "scan_claim_token", "scan_last_error", "scan_next_attempt_at", "scanner_name", "scan_result_code", "updated_at",
    ))
    _audit(
        actor=None,
        actor_kind="system",
        actor_label=scanner_name,
        profile=attachment.profile,
        action=(
            HealthAccessAuditEvent.Action.ATTACHMENT_SCAN_CLEAN
            if clean else HealthAccessAuditEvent.Action.ATTACHMENT_QUARANTINED
        ),
        attachment=attachment,
    )
    return attachment


def _record_storage_delete_failure(*, attachment, error):
    MedicalRecordAttachment.objects.filter(
        pk=attachment.pk,
        deleted_at__isnull=False,
        storage_deleted_at__isnull=True,
    ).update(
        storage_delete_attempts=models.F("storage_delete_attempts") + 1,
        storage_delete_last_error=(str(error) or "Private storage deletion failed.")[:240],
        updated_at=timezone.now(),
    )


def _mark_storage_deleted(*, attachment):
    MedicalRecordAttachment.objects.filter(
        pk=attachment.pk,
        deleted_at__isnull=False,
        storage_deleted_at__isnull=True,
    ).update(
        storage_deleted_at=timezone.now(),
        storage_delete_last_error="",
        updated_at=timezone.now(),
    )


def _purge_storage_reference(*, namespace, key):
    provider = FirebaseProviderRegistry().storage()
    reference = ObjectReference(namespace=namespace, key=key)
    if provider.exists(reference):
        provider.delete(reference)


def delete_medical_attachment(*, actor, attachment: MedicalRecordAttachment) -> bool:
    """Hide the attachment immediately; return whether its private object was purged."""
    if not can_access_profile(actor=actor, profile=attachment.profile, scope="records.write"):
        raise PermissionDenied("Explicit records.write access is required.")
    with transaction.atomic():
        locked = MedicalRecordAttachment.objects.select_for_update().filter(
            pk=attachment.pk,
            deleted_at__isnull=True,
        ).select_related("profile", "record").first()
        if locked is None:
            return False
        locked.deleted_at = timezone.now()
        locked.save(update_fields=("deleted_at", "updated_at"))
        _audit(
            actor=actor,
            profile=locked.profile,
            action=HealthAccessAuditEvent.Action.ATTACHMENT_DELETED,
            attachment=locked,
        )
    try:
        _purge_storage_reference(namespace=locked.storage_namespace, key=locked.storage_key)
    except Exception as exc:
        _record_storage_delete_failure(attachment=locked, error=exc)
        return False
    _mark_storage_deleted(attachment=locked)
    return True


def purge_deleted_health_attachments(*, limit=50):
    """Retry storage deletion for tombstoned attachments; safe to run repeatedly."""
    limit = max(1, min(int(limit), 200))
    purged = 0
    retried = 0
    pending = MedicalRecordAttachment.objects.filter(
        deleted_at__isnull=False,
        storage_deleted_at__isnull=True,
    ).order_by("deleted_at")[:limit]
    for attachment in pending:
        try:
            _purge_storage_reference(namespace=attachment.storage_namespace, key=attachment.storage_key)
        except Exception as exc:
            _record_storage_delete_failure(attachment=attachment, error=exc)
            retried += 1
            continue
        _mark_storage_deleted(attachment=attachment)
        purged += 1
    return {"purged": purged, "retried": retried}
