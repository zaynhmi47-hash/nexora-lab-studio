import hashlib
import io
import json
import uuid
from xml.sax.saxutils import escape

import qrcode
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.academic.graduation_services import build_student_graduation_readiness
from apps.academic.models import (
    AcademicEnrollment,
    AcademicGraduationDecision,
    AcademicIssuedDocument,
)
from apps.academic.transcript_services import build_student_transcript
from apps.organizations.models import Membership


def canonical_document_hash(snapshot):
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _document_snapshot(*, organization, membership, issued_at, serial_number, document_type, payload):
    return {
        "document_type": document_type,
        "organization": {"id": str(organization.pk), "name": organization.name},
        "student": {"reference": str(membership.user_id), "label": membership.user.email},
        "serial_number": serial_number,
        "issued_at": issued_at.isoformat(),
        **payload,
    }


@transaction.atomic
def issue_official_document(*, organization, membership, issued_by, document_type):
    membership = Membership.objects.select_for_update().filter(
        pk=membership.pk, organization=organization, status=Membership.Status.ACTIVE,
    ).select_related("user").first()
    if membership is None:
        raise ValidationError({"membership": "An active recipient membership in this organization is required."})

    issued_at = timezone.now()
    payload = {}
    prefixes = {
        AcademicIssuedDocument.DocumentType.TRANSCRIPT: "TRX",
        AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE: "GRD",
        AcademicIssuedDocument.DocumentType.STUDENT_STATUS_LETTER: "STS",
    }
    if document_type not in prefixes:
        raise ValidationError({"document_type": "Unsupported academic document type."})

    if document_type == AcademicIssuedDocument.DocumentType.TRANSCRIPT:
        transcript = build_student_transcript(organization=organization, membership=membership)
        if not transcript["records"]:
            raise ValidationError({"transcript": "An official transcript requires at least one published final grade."})
        payload["transcript"] = transcript

    elif document_type == AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE:
        decision = AcademicGraduationDecision.objects.filter(
            organization=organization, membership=membership, deleted_at__isnull=True,
        ).select_related("cohort", "cohort__program", "cohort__curriculum_version", "yudisium_session").order_by("-version").first()
        if decision is None or decision.decision != AcademicGraduationDecision.Decision.APPROVED:
            raise ValidationError({
                "graduation_decision": "A current approved institutional graduation decision is required."
            })
        if decision.yudisium_session_id is None or decision.yudisium_session.status != "completed":
            raise ValidationError({
                "yudisium_session": "A completed yudisium session is required before issuing a graduation certificate."
            })
        session = decision.yudisium_session
        present_count = session.committee_members.filter(attendance="present", deleted_at__isnull=True).count()
        readiness = build_student_graduation_readiness(
            organization=organization, membership=membership,
        )
        if readiness["status"] != "ready_for_institutional_review":
            raise ValidationError({
                "graduation_readiness": "The student's academic readiness has changed; a new institutional review is required."
            })
        payload["graduation"] = {
            "cohort_code": decision.cohort.code,
            "program_name": decision.cohort.program.name,
            "curriculum_title": decision.cohort.curriculum_version.title,
            "decision_reference": decision.reference_number,
            "decision_version": decision.version,
            "decision_at": decision.decided_at.isoformat(),
            "decision_reason": decision.reason,
            "yudisium_session": {
                "id": str(session.pk),
                "title": session.title,
                "scheduled_at": session.scheduled_at.isoformat(),
                "location": session.location,
                "quorum_required": session.quorum_required,
                "committee_present": present_count,
            },
            "readiness_snapshot": decision.readiness_snapshot,
        }

    elif document_type == AcademicIssuedDocument.DocumentType.STUDENT_STATUS_LETTER:
        enrollments = list(AcademicEnrollment.objects.active().filter(
            organization=organization,
            membership=membership,
            role=AcademicEnrollment.Role.STUDENT,
            status=AcademicEnrollment.Status.ACTIVE,
        ).select_related(
            "classroom__program", "classroom__cohort", "term",
        ).order_by("term__starts_on", "classroom__program__code"))
        if not enrollments:
            raise ValidationError({
                "enrollment": "An active student academic enrollment is required for a status letter."
            })
        payload["enrollments"] = [{
            "program_name": item.classroom.program.name,
            "cohort_code": item.classroom.cohort.code if item.classroom.cohort_id else None,
            "term_code": item.term.code,
            "term_name": item.term.name,
            "term_starts_on": item.term.starts_on.isoformat(),
            "term_ends_on": item.term.ends_on.isoformat(),
        } for item in enrollments]

    serial_number = f"{prefixes[document_type]}-{issued_at:%Y}-{uuid.uuid4().hex[:12].upper()}"
    snapshot = _document_snapshot(
        organization=organization,
        membership=membership,
        issued_at=issued_at,
        serial_number=serial_number,
        document_type=document_type,
        payload=payload,
    )
    document = AcademicIssuedDocument(
        organization=organization,
        membership=membership,
        document_type=document_type,
        serial_number=serial_number,
        document_snapshot=snapshot,
        content_hash=canonical_document_hash(snapshot),
        issued_at=issued_at,
        issued_by=issued_by,
    )
    document.full_clean()
    document.save()
    return document


def issue_official_transcript(*, organization, membership, issued_by):
    return issue_official_document(
        organization=organization,
        membership=membership,
        issued_by=issued_by,
        document_type=AcademicIssuedDocument.DocumentType.TRANSCRIPT,
    )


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
    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Dokumen Akademik {document.serial_number}",
        author=snapshot["organization"]["name"],
    )
    styles = getSampleStyleSheet()
    titles = {
        AcademicIssuedDocument.DocumentType.TRANSCRIPT: "TRANSKRIP AKADEMIK RESMI",
        AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE: "SERTIFIKAT KELULUSAN INSTITUSIONAL",
        AcademicIssuedDocument.DocumentType.STUDENT_STATUS_LETTER: "SURAT KETERANGAN STATUS MAHASISWA",
    }
    story = [
        Paragraph(escape(snapshot["organization"]["name"]), styles["Title"]),
        Paragraph(titles[document.document_type], styles["Heading2"]),
        Paragraph(f"Nomor dokumen: {escape(document.serial_number)}", styles["Normal"]),
        Paragraph(f"Nama/identitas penerima: {escape(snapshot['student']['label'])}", styles["Normal"]),
        Paragraph(f"Diterbitkan: {document.issued_at:%d-%m-%Y %H:%M UTC}", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]

    if document.document_type == AcademicIssuedDocument.DocumentType.TRANSCRIPT:
        transcript = snapshot["transcript"]
        rows = [["Kode", "Mata kuliah", "SKS", "Nilai", "Hasil"]]
        for record in transcript["records"]:
            rows.append([
                escape(record["course_code"]), escape(record["course_name"]),
                str(record["credit_units"]), escape(record["final_score"] or "—"),
                escape(record["outcome"]),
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
        ]))
        story.extend([table, Spacer(1, 8 * mm)])
        gpa = transcript.get("gpa") or {}
        story.append(Paragraph(
            f"IPK: {escape(str(gpa.get('value') if gpa.get('available') else 'Belum tersedia'))}"
            f" · SKS dihitung: {gpa.get('credit_units', 0)}",
            styles["Normal"],
        ))

    elif document.document_type == AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE:
        graduation = snapshot["graduation"]
        story.extend([
            Paragraph(
                f"Dengan ini institusi menerangkan bahwa penerima telah memperoleh keputusan kelulusan "
                f"berdasarkan keputusan institusi nomor <b>{escape(graduation['decision_reference'])}</b>.",
                styles["BodyText"],
            ),
            Spacer(1, 5 * mm),
            Paragraph(f"Program studi: {escape(graduation['program_name'])}", styles["Normal"]),
            Paragraph(f"Angkatan: {escape(graduation['cohort_code'])}", styles["Normal"]),
            Paragraph(f"Kurikulum: {escape(graduation['curriculum_title'])}", styles["Normal"]),
            Paragraph(f"Referensi keputusan: {escape(graduation['decision_reference'])}", styles["Normal"]),
            Paragraph(f"Sidang yudisium: {escape(graduation['yudisium_session']['title'])}", styles["Normal"]),
            Paragraph(f"Tanggal sidang: {escape(graduation['yudisium_session']['scheduled_at'])}", styles["Normal"]),
            Paragraph(
                f"Kuorum: {graduation['yudisium_session']['committee_present']} dari "
                f"{graduation['yudisium_session']['quorum_required']} anggota hadir",
                styles["Normal"],
            ),
        ])

    elif document.document_type == AcademicIssuedDocument.DocumentType.STUDENT_STATUS_LETTER:
        story.append(Paragraph(
            "Berdasarkan data akademik institusi pada tanggal penerbitan, yang bersangkutan tercatat "
            "memiliki status mahasiswa aktif pada periode berikut:",
            styles["BodyText"],
        ))
        for enrollment in snapshot["enrollments"]:
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph(f"Program studi: {escape(enrollment['program_name'])}", styles["Normal"]))
            story.append(Paragraph(
                f"Periode: {escape(enrollment['term_code'])} — {escape(enrollment['term_name'])}",
                styles["Normal"],
            ))
            if enrollment["cohort_code"]:
                story.append(Paragraph(f"Angkatan: {escape(enrollment['cohort_code'])}", styles["Normal"]))

    story.extend([
        Spacer(1, 8 * mm),
        Paragraph(f"SHA-256: {escape(document.content_hash)}", styles["Code"]),
    ])
    qr_buffer = io.BytesIO()
    qrcode.make(verification_url).save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    story.extend([
        Spacer(1, 5 * mm),
        Paragraph("Verifikasi dokumen", styles["Heading3"]),
        Image(qr_buffer, width=30 * mm, height=30 * mm),
        Paragraph(escape(verification_url), styles["Normal"]),
        Paragraph(
            "Dokumen ini merupakan rekaman penerbitan institusi. QR memeriksa status dan integritas "
            "dokumen; bukan tanda tangan elektronik tersertifikasi.",
            styles["Italic"],
        ),
    ])
    pdf.build(story)
    buffer.seek(0)
    return buffer
