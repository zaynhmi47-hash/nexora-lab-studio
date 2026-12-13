import hashlib
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.academic.graduation_storage import (
    download_graduation_evidence,
    upload_graduation_evidence,
    validate_graduation_evidence_file,
)


def pdf_file(name="thesis.pdf", content=b"%PDF-1.7\nprivate evidence"):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def test_graduation_evidence_accepts_pdf_signature_and_extension():
    uploaded = pdf_file()
    filename, content_type = validate_graduation_evidence_file(uploaded)

    assert filename == "thesis.pdf"
    assert content_type == "application/pdf"


def test_graduation_evidence_rejects_mismatched_file_signature():
    uploaded = pdf_file(content=b"not a pdf")

    with pytest.raises(ValueError, match="Isi file"):
        validate_graduation_evidence_file(uploaded)


def test_graduation_evidence_rejects_mismatched_extension():
    uploaded = pdf_file(name="thesis.png")

    with pytest.raises(ValueError, match="Ekstensi"):
        validate_graduation_evidence_file(uploaded)


def test_graduation_evidence_rejects_unsupported_content_type():
    uploaded = SimpleUploadedFile("archive.zip", b"PK\\x03\\x04", content_type="application/zip")

    with pytest.raises(ValueError, match="Format bukti"):
        validate_graduation_evidence_file(uploaded)


def test_upload_uses_tenant_scoped_private_object_reference():
    provider = Mock()
    provider.provider_name = "firebase"
    organization = SimpleNamespace(pk="org-1")
    membership = SimpleNamespace(pk="member-1")
    requirement = SimpleNamespace(pk="requirement-1")

    with patch("apps.academic.graduation_storage.FirebaseProviderRegistry") as registry:
        registry.return_value.storage.return_value = provider
        result = upload_graduation_evidence(
            organization=organization, membership=membership,
            requirement=requirement, uploaded_file=pdf_file(),
        )

    assert result["reference"].startswith(
        "firebase://academic-graduation-evidence/org-1/member-1/requirement-1/"
    )
    assert result["provider"] == "firebase"
    assert result["size_bytes"] > 0
    assert len(result["checksum"]) == 64
    provider.upload.assert_called_once()


def test_download_uses_only_stored_private_firebase_reference():
    evidence = SimpleNamespace(
        storage_provider="firebase",
        evidence_reference="firebase://academic-graduation-evidence/org-1/member-1/req-1/file.pdf",
        evidence_checksum=hashlib.sha256(b"%PDF-1.7").hexdigest(),
    )
    provider = Mock()
    provider.download.return_value = b"%PDF-1.7"

    with patch("apps.academic.graduation_storage.FirebaseProviderRegistry") as registry:
        registry.return_value.storage.return_value = provider
        content = download_graduation_evidence(evidence=evidence)

    assert content == b"%PDF-1.7"
    reference = provider.download.call_args.args[0]
    assert reference.namespace == "academic-graduation-evidence"
    assert reference.key == "org-1/member-1/req-1/file.pdf"
