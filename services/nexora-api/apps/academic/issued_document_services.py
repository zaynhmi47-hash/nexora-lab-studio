import hashlib
import io
import json
import uuid
from datetime import timezone as datetime_timezone

import qrcode
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.academic.models import AcademicIssuedDocument
from apps.academic.transcript_services import build_student_transcript


def canonical_document_hash(snapshot):
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@transaction.atomic
def issue_official_transcript(*, organization, membership, issued_by, verification_base_url):
    if membership.organization_id != organization.pk or membership.status != "active":
        raise ValidationError({"membership": "An active recipient membership in this organization is required."})
    transcript = build_student_transcript(organization=organization, membership=membership)
    if not transcript["records"]:
        raise ValidationError({"transcript": "An official transcript requires at least one published final grade."})
    issued_at = timezone.now()
    serial_number = f"TRX-{issued_at:%Y}-{uuid.uuid4().hex[:12].upper()}"
    snapshot = {
        "document_type": AcademicIssuedDocument.DocumentType.TRANSCRIPT,
        "organization": {"id": str(organization.pk), "name": organization.name},
        "student": {"reference": str(membership.user_id), "label": membership.user.email},
        "serial_number": serial_number,
        "issued_at": issued_at.isoformat(),
        "transcript": transcript,
    }
    document = AcademicIssuedDocument(
        organization=organization,
        membership=membership,
        document_type=AcademicIssuedDocument.DocumentType.TRANSCRIPT,
        serial_number=serial_number,
        document_snapshot=snapshot,
        content_hash=canonical_document_hash(snapshot),
        issued_at=issued_at,
        issued_by=issued_by,
    )
    document.full_clean()
    document.save()
    document.verification_url = f"{verification_base_url.rstrip('/')}/{document.public_token}/"
    return document


@transaction.atomic
def revoke_official_document(*, document, revoked_by, reason):
    if document.status == AcademicIssuedDocument.Status.REVOKED:
        raise ValidationError({"status": "Document has already been revoked."})
    reason = reason.strip()
    if not reason:
        raise ValidationError({"reason": "A revocation reason is required."})
    document.status = AcademicIssuedDocument.Status.REVOKED
    document.revoked_at = timezone.now()
    document.revoked_by = revoked_by
    document.revocation_reason = reason
    document.full_clean()
    document.save(update_fields=("status", "revoked_at", "revoked_by", "revocation_reason", "updated_at"))
    return document


def verify_official_document(*, token):
    document = AcademicIssuedDocument.objects.select_related("organization").filter(
        public_token=token, deleted_at__isnull=True,
    ).first()
    if document is None:
        return None
    intact = canonical_document_hash(document.document_snapshot) == document.content_hash
    valid = intact and document.status == AcademicIssuedDocument.Status.ISSUED
    return {
        "valid": valid,
        "integrity": "intact" if intact else "failed",
        "status": document.status,
        "document_type": document.get_document_type_display(),
        "serial_number": document.serial_number,
        "organization": document.organization.name,
        "issued_at": document.issued_at.isoformat(),
    }


def render_official_transcript_pdf(*, document, verification_url):
    if canonical_document_hash(document.document_snapshot) != document.content_hash:
        raise ValidationError({"document": "Document integrity check failed."})
    snapshot = document.document_snapshot
    transcript = snapshot["transcript"]
    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Transkrip Akademik {document.serial_number}",
        author=snapshot["organization"]["name"],
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(snapshot["organization"]["name"], styles["Title"]),
        Paragraph("TRANSKRIP AKADEMIK RESMI", styles["Heading2"]),
        Paragraph(f"Nomor dokumen: {document.serial_number}", styles["Normal"]),
        Paragraph(f"Identitas penerima: {snapshot['student']['label']}", styles["Normal"]),
        Paragraph(f"Diterbitkan: {document.issued_at:%d-%m-%Y %H:%M UTC}", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]
    rows = [["Kode", "Mata kuliah", "SKS", "Nilai", "Hasil"]]
    for record in transcript["records"]:
        rows.append([
            record["course_code"], record["course_name"], str(record["credit_units"]),
            record["final_score"] or "—", record["outcome"],
        ])
    table = Table(rows, repeatRows=1, colWidths=[22 * mm, 78 * mm, 14 * mm, 18 * mm, 28 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([table, Spacer(1, 8 * mm)])
    gpa = transcript.get("gpa") or {}
    story.append(Paragraph(
        f"IPK: {gpa.get('value') if gpa.get('available') else 'Belum tersedia'}"
        f" · SKS dihitung: {gpa.get('credit_units', 0)}",
        styles["Normal"],
    ))
    story.append(Paragraph(f"SHA-256: {document.content_hash}", styles["Code"]))
    qr_buffer = io.BytesIO()
    qr = qrcode.make(verification_url)
    qr.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    story.extend([Spacer(1, 5 * mm), Paragraph("Verifikasi dokumen", styles["Heading3"]),
                  Image(qr_buffer, width=30 * mm, height=30 * mm),
                  Paragraph(verification_url, styles["Normal"])])
    story.append(Paragraph(
        "Dokumen elektronik ini diterbitkan oleh institusi melalui Nexora Dignity. "
        "Keabsahan dapat diperiksa melalui tautan atau QR verifikasi.",
        styles["Italic"],
    ))
    pdf.build(story)
    buffer.seek(0)
    return buffer
