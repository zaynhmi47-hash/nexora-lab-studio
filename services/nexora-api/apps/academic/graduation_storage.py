from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import PurePosixPath
from uuid import uuid4

from django.utils import timezone
from django.utils.text import get_valid_filename

from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.storage.ports.object_storage import UploadRequest

MAX_GRADUATION_EVIDENCE_BYTES = 15 * 1024 * 1024
ALLOWED_EVIDENCE_TYPES = {
    "application/pdf": (".pdf", b"%PDF-"),
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
}


def validate_graduation_evidence_file(uploaded_file):
    if uploaded_file.size <= 0:
        raise ValueError("File bukti tidak boleh kosong.")
    if uploaded_file.size > MAX_GRADUATION_EVIDENCE_BYTES:
        raise ValueError("Ukuran file bukti maksimal 15 MB.")
    content_type = (uploaded_file.content_type or "").lower()
    allowed = ALLOWED_EVIDENCE_TYPES.get(content_type)
    if allowed is None:
        raise ValueError("Format bukti harus PDF, JPG, atau PNG.")
    extension, signature = allowed
    filename = get_valid_filename(PurePosixPath(uploaded_file.name or "evidence").name)
    if not filename.lower().endswith(extension):
        raise ValueError("Ekstensi file tidak sesuai dengan tipe konten.")
    header = uploaded_file.read(len(signature))
    uploaded_file.seek(0)
    if not header.startswith(signature):
        raise ValueError("Isi file tidak cocok dengan tipe konten yang dikirim.")
    return filename, content_type


def upload_graduation_evidence(*, organization, membership, requirement, uploaded_file):
    filename, content_type = validate_graduation_evidence_file(uploaded_file)
    key = "/".join((
        str(organization.pk), str(membership.pk), str(requirement.pk),
        uuid4().hex, filename,
    ))
    reference = ObjectReference(namespace="academic-graduation-evidence", key=key)
    digest = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
    uploaded_file.seek(0)
    provider = FirebaseProviderRegistry().storage()
    provider.upload(UploadRequest(
        reference=reference,
        content=uploaded_file,
        content_type=content_type,
        metadata={
            "organization_id": str(organization.pk),
            "membership_id": str(membership.pk),
            "requirement_id": str(requirement.pk),
            "purpose": "academic_graduation_evidence",
            "sha256": digest.hexdigest(),
        },
    ))
    return {
        "reference": f"firebase://{reference.namespace}/{reference.key}",
        "provider": provider.provider_name,
        "filename": filename,
        "content_type": content_type,
        "size_bytes": uploaded_file.size,
        "checksum": digest.hexdigest(),
        "object_reference": reference,
    }


def _graduation_evidence_reference(evidence):
    if evidence.storage_provider != "firebase" or not evidence.evidence_reference.startswith("firebase://"):
        raise ValueError("Bukti ini tidak memiliki objek file privat.")
    value = evidence.evidence_reference.removeprefix("firebase://")
    namespace, separator, key = value.partition("/")
    if not separator or namespace != "academic-graduation-evidence" or not key:
        raise ValueError("Referensi objek bukti tidak valid.")
    return ObjectReference(namespace=namespace, key=key)


def download_graduation_evidence(*, evidence):
    reference = _graduation_evidence_reference(evidence)
    content = FirebaseProviderRegistry().storage().download(reference)
    if evidence.evidence_checksum and hashlib.sha256(content).hexdigest() != evidence.evidence_checksum:
        raise ValueError("Integritas file bukti tidak valid.")
    return content


def create_graduation_evidence_access(*, evidence):
    reference = _graduation_evidence_reference(evidence)
    expires_at = timezone.now() + timedelta(minutes=2)
    access = FirebaseProviderRegistry().storage().create_access_reference(
        reference, expires_at=expires_at,
    )
    if not access.url:
        raise ValueError("Storage provider tidak menghasilkan tautan akses.")
    return {"url": access.url, "expires_at": expires_at.isoformat()}
