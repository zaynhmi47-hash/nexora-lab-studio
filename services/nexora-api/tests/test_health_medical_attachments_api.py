from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.health.models import HealthAccessAuditEvent, HealthProfile, MedicalRecord, MedicalRecordAttachment
from apps.identity.models import NexoraUser


class FakeStorage:
    def __init__(self):
        self.uploaded = {}

    def upload(self, request):
        self.uploaded[(request.reference.namespace, request.reference.key)] = request.content

    def delete(self, reference):
        self.uploaded.pop((reference.namespace, reference.key), None)

    def download(self, reference):
        return self.uploaded[(reference.namespace, reference.key)]

    def exists(self, reference):
        return (reference.namespace, reference.key) in self.uploaded


class FakeRegistry:
    storage_instance = FakeStorage()

    def storage(self):
        return self.storage_instance


def make_user(email):
    return NexoraUser.objects.create(email=email, status=NexoraUser.Status.ACTIVE)


def make_record(owner):
    profile = HealthProfile.objects.create(owner=owner, display_name="Private health")
    record = MedicalRecord.objects.create(
        profile=profile,
        record_type=MedicalRecord.RecordType.OTHER,
        title="Test document",
        description="",
        occurred_at=timezone.now(),
        source_type=MedicalRecord.SourceType.PATIENT_REPORTED,
        recorded_by=owner,
    )
    return profile, record


@pytest.mark.django_db
def test_owner_can_upload_attachment_but_download_waits_for_clean_scan(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("lab-result.pdf", b"%PDF-1.7\nprivate", content_type="application/pdf")

    response = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )

    assert response.status_code == 201
    data = response.data["data"]
    assert data["scanStatus"] == "pending"
    assert "storageKey" not in data
    attachment = MedicalRecordAttachment.objects.get(pk=data["id"])
    assert attachment.profile_id == profile.pk
    assert attachment.storage_key not in str(response.data)
    download = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )
    assert download.status_code == 409
    assert download.data["code"] == "ATTACHMENT_SCAN_PENDING"
    assert not HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_READ,
    ).exists()


@pytest.mark.django_db
def test_unrelated_user_cannot_list_or_download_medical_attachments(monkeypatch):
    from apps.health.services import attachments

    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: FakeRegistry())
    owner = make_user("attachment-owner@example.com")
    stranger = make_user("attachment-stranger@example.com")
    profile, record = make_record(owner)
    attachment = MedicalRecordAttachment.objects.create(
        record=record,
        profile=profile,
        uploaded_by=owner,
        original_filename="private.pdf",
        content_type="application/pdf",
        size_bytes=8,
        checksum_sha256="a" * 64,
        storage_key=f"profiles/{profile.pk}/records/{record.pk}/private-object",
    )
    client = APIClient()
    client.force_authenticate(user=stranger)

    listing = client.get(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
    )
    download = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )

    assert listing.status_code == 404
    assert download.status_code == 404


@pytest.mark.django_db
def test_upload_rejects_extension_mime_or_signature_mismatch(monkeypatch):
    from apps.health.services import attachments

    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: FakeRegistry())
    owner = make_user("attachment-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("lab-result.pdf", b"not a pdf", content_type="application/pdf")

    response = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )

    assert response.status_code == 400
    assert MedicalRecordAttachment.objects.count() == 0


@pytest.mark.django_db
def test_clean_scanned_attachment_can_be_downloaded_and_access_is_audited(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-clean-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("lab-result.pdf", b"%PDF-1.7\\nprivate", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    claim_token = uuid4()
    attachment.scan_status = MedicalRecordAttachment.ScanStatus.SCANNING
    attachment.scan_claim_token = claim_token
    attachment.save(update_fields=("scan_status", "scan_claim_token", "updated_at"))
    attachments.complete_attachment_scan(
        attachment_id=attachment.pk,
        claim_token=claim_token,
        scanner_name="test-scanner",
        clean=True,
        result_code="CLEAN",
    )
    downloaded = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )

    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-1.7\\nprivate"
    assert downloaded["Cache-Control"] == "private, no-store, max-age=0"
    assert downloaded["X-Content-Type-Options"] == "nosniff"
    assert HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_READ,
    ).count() == 1


@pytest.mark.django_db
def test_listing_attachment_metadata_is_audited_and_never_exposes_storage_key():
    owner = make_user("attachment-list-owner@example.com")
    profile, record = make_record(owner)
    attachment = MedicalRecordAttachment.objects.create(
        record=record,
        profile=profile,
        uploaded_by=owner,
        original_filename="private.pdf",
        content_type="application/pdf",
        size_bytes=8,
        checksum_sha256="b" * 64,
        storage_key=f"profiles/{profile.pk}/records/{record.pk}/private-object",
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
    )

    assert response.status_code == 200
    assert response.data["data"][0]["id"] == str(attachment.pk)
    assert "storageKey" not in response.data["data"][0]
    assert attachment.storage_key not in str(response.data)
    assert HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_LISTED,
    ).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("result.pdf", b"%PDF-1.7", "image/png"),
        ("result.exe", b"MZ\\x00\\x00", "application/octet-stream"),
        ("result.png", b"not-a-png", "image/png"),
    ],
)
def test_upload_rejects_unsupported_or_mismatched_file_headers(
    monkeypatch, filename, content, content_type,
):
    from apps.health.services import attachments

    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: FakeRegistry())
    owner = make_user(f"attachment-invalid-{filename}@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile(filename, content, content_type=content_type)

    response = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )

    assert response.status_code == 400
    assert MedicalRecordAttachment.objects.filter(profile=profile).count() == 0


@pytest.mark.django_db
def test_upload_rejects_file_larger_than_fifteen_megabytes(monkeypatch):
    from apps.health.services import attachments

    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: FakeRegistry())
    owner = make_user("attachment-large-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile(
        "large-result.pdf",
        b"%PDF-" + (b"x" * (15 * 1024 * 1024)),
        content_type="application/pdf",
    )

    response = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )

    assert response.status_code == 400
    assert MedicalRecordAttachment.objects.filter(profile=profile).count() == 0


@pytest.mark.django_db
def test_quarantined_attachment_cannot_be_downloaded(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-quarantine-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("suspect.pdf", b"%PDF-1.7\\nmalware", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    claim_token = uuid4()
    attachment.scan_status = MedicalRecordAttachment.ScanStatus.SCANNING
    attachment.scan_claim_token = claim_token
    attachment.save(update_fields=("scan_status", "scan_claim_token", "updated_at"))
    attachments.complete_attachment_scan(
        attachment_id=attachment.pk,
        claim_token=claim_token,
        scanner_name="test-scanner",
        clean=False,
        result_code="MALWARE_DETECTED",
    )
    downloaded = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )

    assert downloaded.status_code == 403
    attachment.refresh_from_db()
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.QUARANTINED


@pytest.mark.django_db
def test_health_scan_worker_marks_clean_and_records_system_actor(monkeypatch):
    from apps.health.services import attachment_scanner, attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    monkeypatch.setattr(attachment_scanner, "FirebaseProviderRegistry", lambda: registry)
    monkeypatch.setattr(attachment_scanner, "scan_upload_bytes", lambda content: "clamav")
    owner = make_user("attachment-worker-clean@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("clean.pdf", b"%PDF-1.7\\nclean", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    result = attachment_scanner.process_pending_health_attachment_scans(limit=5)

    attachment.refresh_from_db()
    scan_event = HealthAccessAuditEvent.objects.get(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_SCAN_CLEAN,
    )
    assert result == {"clean": 1, "quarantined": 0, "retried": 0}
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.CLEAN
    assert attachment.scan_attempts == 1
    assert scan_event.actor is None
    assert scan_event.actor_kind == "system"
    assert scan_event.actor_label == "clamav"


@pytest.mark.django_db
def test_health_scan_worker_retries_when_clamav_is_unavailable(monkeypatch):
    from apps.health.services import attachment_scanner, attachments
    from infrastructure.security.clamav import MalwareScannerUnavailable

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    monkeypatch.setattr(attachment_scanner, "FirebaseProviderRegistry", lambda: registry)

    def unavailable(_content):
        raise MalwareScannerUnavailable("ClamAV is offline.")

    monkeypatch.setattr(attachment_scanner, "scan_upload_bytes", unavailable)
    owner = make_user("attachment-worker-retry@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("retry.pdf", b"%PDF-1.7\\nretry", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    result = attachment_scanner.process_pending_health_attachment_scans(limit=5)

    attachment.refresh_from_db()
    assert result == {"clean": 0, "quarantined": 0, "retried": 1}
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.PENDING
    assert attachment.scan_claim_token is None
    assert "offline" in attachment.scan_last_error.lower()
    download = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )
    assert download.status_code == 409


@pytest.mark.django_db
def test_health_scan_worker_quarantines_clamav_malware_verdict(monkeypatch):
    from apps.health.services import attachment_scanner, attachments
    from infrastructure.security.clamav import MalwareDetected

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    monkeypatch.setattr(attachment_scanner, "FirebaseProviderRegistry", lambda: registry)

    def infected(_content):
        raise MalwareDetected("Malware signature detected.")

    monkeypatch.setattr(attachment_scanner, "scan_upload_bytes", infected)
    owner = make_user("attachment-worker-infected@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("infected.pdf", b"%PDF-1.7\\ninfected", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    result = attachment_scanner.process_pending_health_attachment_scans(limit=5)

    attachment.refresh_from_db()
    assert result == {"clean": 0, "quarantined": 1, "retried": 0}
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.QUARANTINED
    assert attachment.scan_result_code == "MALWARE_DETECTED"


@pytest.mark.django_db
def test_stale_scan_claim_cannot_overwrite_newer_worker_verdict():
    from apps.health.services.attachments import complete_attachment_scan

    owner = make_user("attachment-fencing-owner@example.com")
    profile, record = make_record(owner)
    attachment = MedicalRecordAttachment.objects.create(
        record=record,
        profile=profile,
        uploaded_by=owner,
        original_filename="fenced.pdf",
        content_type="application/pdf",
        size_bytes=8,
        checksum_sha256="c" * 64,
        storage_key=f"profiles/{profile.pk}/records/{record.pk}/fenced-object",
        scan_status=MedicalRecordAttachment.ScanStatus.SCANNING,
        scan_claim_token=uuid4(),
    )
    current_token = attachment.scan_claim_token
    stale_result = complete_attachment_scan(
        attachment_id=attachment.pk,
        claim_token=uuid4(),
        scanner_name="stale-worker",
        clean=True,
        result_code="CLEAN",
    )

    attachment.refresh_from_db()
    assert stale_result is None
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.SCANNING
    assert attachment.scan_claim_token == current_token
    assert not HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_SCAN_CLEAN,
    ).exists()


@pytest.mark.django_db
def test_health_scan_worker_applies_backoff_and_retries_after_due_time(monkeypatch):
    from datetime import timedelta

    from django.utils import timezone

    from apps.health.services import attachment_scanner, attachments
    from infrastructure.security.clamav import MalwareScannerUnavailable

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    monkeypatch.setattr(attachment_scanner, "FirebaseProviderRegistry", lambda: registry)

    def unavailable(_content):
        raise MalwareScannerUnavailable("ClamAV is offline.")

    monkeypatch.setattr(attachment_scanner, "scan_upload_bytes", unavailable)
    owner = make_user("attachment-worker-backoff@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile(
        "backoff.pdf", b"%PDF-1.7\\nbackoff", content_type="application/pdf",
    )
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])

    first = attachment_scanner.process_pending_health_attachment_scans(limit=5)
    attachment.refresh_from_db()
    first_retry_at = attachment.scan_next_attempt_at

    second = attachment_scanner.process_pending_health_attachment_scans(limit=5)
    attachment.refresh_from_db()

    assert first == {"clean": 0, "quarantined": 0, "retried": 1}
    assert first_retry_at is not None
    assert first_retry_at >= timezone.now() + timedelta(seconds=25)
    assert second == {"clean": 0, "quarantined": 0, "retried": 0}
    assert attachment.scan_attempts == 1
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.PENDING

    attachment.scan_next_attempt_at = timezone.now() - timedelta(seconds=1)
    attachment.save(update_fields=("scan_next_attempt_at", "updated_at"))
    monkeypatch.setattr(attachment_scanner, "scan_upload_bytes", lambda _content: "clamav")

    third = attachment_scanner.process_pending_health_attachment_scans(limit=5)
    attachment.refresh_from_db()

    assert third == {"clean": 1, "quarantined": 0, "retried": 0}
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.CLEAN
    assert attachment.scan_next_attempt_at is None
    assert attachment.scan_attempts == 2
@pytest.mark.django_db
def test_download_rechecks_stored_object_integrity_and_quarantines_tampering(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-tampered-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    original = b"%PDF-1.7\\noriginal"
    upload = SimpleUploadedFile("result.pdf", original, content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])
    claim_token = uuid4()
    attachment.scan_status = MedicalRecordAttachment.ScanStatus.SCANNING
    attachment.scan_claim_token = claim_token
    attachment.save(update_fields=("scan_status", "scan_claim_token", "updated_at"))
    attachments.complete_attachment_scan(
        attachment_id=attachment.pk,
        claim_token=claim_token,
        scanner_name="test-scanner",
        clean=True,
        result_code="CLEAN",
    )
    registry.storage_instance.uploaded[
        (attachment.storage_namespace, attachment.storage_key)
    ] = b"%PDF-1.7\\nmodified"

    response = client.get(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/download/",
    )

    assert response.status_code == 409
    assert response.data["code"] == "ATTACHMENT_INTEGRITY_FAILED"
    attachment.refresh_from_db()
    assert attachment.scan_status == MedicalRecordAttachment.ScanStatus.QUARANTINED
    assert attachment.scan_result_code == "DOWNLOAD_INTEGRITY_MISMATCH"
    assert not HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_READ,
    ).exists()
    assert HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_QUARANTINED,
        actor_kind="system", actor_label="integrity-check",
    ).exists()

@pytest.mark.django_db
def test_owner_can_delete_attachment_and_storage_object_is_purged(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-delete-owner@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("delete-me.pdf", b"%PDF-1.7\\ndelete", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])
    object_key = (attachment.storage_namespace, attachment.storage_key)
    assert object_key in registry.storage_instance.uploaded

    deleted = client.delete(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/",
    )

    assert deleted.status_code == 204
    attachment.refresh_from_db()
    assert attachment.deleted_at is not None
    assert attachment.storage_deleted_at is not None
    assert object_key not in registry.storage_instance.uploaded
    assert HealthAccessAuditEvent.objects.filter(
        profile=profile,
        action=HealthAccessAuditEvent.Action.ATTACHMENT_DELETED,
        actor=owner,
    ).count() == 1
    listing = client.get(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
    )
    assert listing.status_code == 200
    assert listing.data["data"] == []


@pytest.mark.django_db
def test_storage_delete_failure_hides_attachment_and_purge_worker_retries(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-delete-retry@example.com")
    profile, record = make_record(owner)
    client = APIClient()
    client.force_authenticate(user=owner)
    upload = SimpleUploadedFile("retry-delete.pdf", b"%PDF-1.7\\nretry", content_type="application/pdf")
    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
        {"file": upload},
        format="multipart",
    )
    attachment = MedicalRecordAttachment.objects.get(pk=created.data["data"]["id"])
    object_key = (attachment.storage_namespace, attachment.storage_key)
    original_delete = registry.storage_instance.delete

    def unavailable(reference):
        raise RuntimeError("private object store temporarily unavailable")

    monkeypatch.setattr(registry.storage_instance, "delete", unavailable)
    deleted = client.delete(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/",
    )
    assert deleted.status_code == 202
    attachment.refresh_from_db()
    assert attachment.deleted_at is not None
    assert attachment.storage_deleted_at is None
    assert attachment.storage_delete_attempts == 1
    assert object_key in registry.storage_instance.uploaded

    hidden = client.get(
        f"/api/v1/health/profiles/{profile.pk}/records/{record.pk}/attachments/",
    )
    assert hidden.status_code == 200
    assert hidden.data["data"] == []

    monkeypatch.setattr(registry.storage_instance, "delete", original_delete)
    result = attachments.purge_deleted_health_attachments(limit=10)
    attachment.refresh_from_db()

    assert result == {"purged": 1, "retried": 0}
    assert attachment.storage_deleted_at is not None
    assert object_key not in registry.storage_instance.uploaded


@pytest.mark.django_db
def test_unrelated_user_cannot_delete_private_medical_attachment(monkeypatch):
    from apps.health.services import attachments

    registry = FakeRegistry()
    monkeypatch.setattr(attachments, "FirebaseProviderRegistry", lambda: registry)
    owner = make_user("attachment-delete-owner2@example.com")
    stranger = make_user("attachment-delete-stranger@example.com")
    profile, record = make_record(owner)
    attachment = MedicalRecordAttachment.objects.create(
        record=record,
        profile=profile,
        uploaded_by=owner,
        original_filename="private-delete.pdf",
        content_type="application/pdf",
        size_bytes=8,
        checksum_sha256="d" * 64,
        storage_key=f"profiles/{profile.pk}/records/{record.pk}/private-delete",
    )
    client = APIClient()
    client.force_authenticate(user=stranger)

    response = client.delete(
        f"/api/v1/health/profiles/{profile.pk}/attachments/{attachment.pk}/",
    )

    assert response.status_code == 404
    attachment.refresh_from_db()
    assert attachment.deleted_at is None
    assert HealthAccessAuditEvent.objects.filter(
        profile=profile, action=HealthAccessAuditEvent.Action.ATTACHMENT_DELETED,
    ).count() == 0
