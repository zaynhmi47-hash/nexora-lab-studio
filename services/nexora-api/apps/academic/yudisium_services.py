from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.academic.models import (
    AcademicCohort, AcademicYudisiumCommitteeMember, AcademicYudisiumSession,
)
from apps.organizations.models import Membership


def serialize_yudisium_session(session):
    members = list(session.committee_members.filter(deleted_at__isnull=True).select_related("membership__user"))
    present = sum(item.attendance == AcademicYudisiumCommitteeMember.Attendance.PRESENT for item in members)
    chair_present = any(
        item.role == AcademicYudisiumCommitteeMember.Role.CHAIR
        and item.attendance == AcademicYudisiumCommitteeMember.Attendance.PRESENT
        for item in members
    )
    return {
        "id": str(session.pk),
        "cohort_id": str(session.cohort_id),
        "cohort_code": session.cohort.code,
        "program_name": session.cohort.program.name,
        "title": session.title,
        "scheduled_at": session.scheduled_at.isoformat(),
        "location": session.location,
        "meeting_url": session.meeting_url,
        "quorum_required": session.quorum_required,
        "status": session.status,
        "minutes": session.minutes,
        "attendance": {
            "committee_total": len(members),
            "present": present,
            "pending": sum(item.attendance == AcademicYudisiumCommitteeMember.Attendance.PENDING for item in members),
            "absent": sum(item.attendance == AcademicYudisiumCommitteeMember.Attendance.ABSENT for item in members),
            "quorum_met": present >= session.quorum_required and chair_present,
            "chair_present": chair_present,
        },
        "committee": [{
            "id": str(item.pk),
            "membership_id": str(item.membership_id),
            "email": item.membership.user.email,
            "role": item.role,
            "attendance": item.attendance,
            "attendance_note": item.attendance_note,
        } for item in members],
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
    }


@transaction.atomic
def create_yudisium_session(*, organization, cohort_id, created_by, title, scheduled_at,
                             location="", meeting_url="", quorum_required=3):
    cohort = AcademicCohort.objects.select_for_update().filter(
        id=cohort_id, organization=organization, is_active=True,
    ).first()
    if cohort is None:
        raise ValidationError({"cohort_id": "Angkatan aktif tidak ditemukan pada institusi ini."})
    session = AcademicYudisiumSession(
        organization=organization, cohort=cohort, created_by=created_by,
        title=title.strip(), scheduled_at=scheduled_at, location=location.strip(),
        meeting_url=meeting_url.strip(), quorum_required=quorum_required,
        status=AcademicYudisiumSession.Status.SCHEDULED,
    )
    session.full_clean()
    session.save()
    return session


@transaction.atomic
def add_yudisium_committee_member(*, session, membership_id, role, added_by):
    session = AcademicYudisiumSession.objects.select_for_update().get(pk=session.pk)
    if session.status not in (AcademicYudisiumSession.Status.DRAFT, AcademicYudisiumSession.Status.SCHEDULED):
        raise ValidationError({"session": "Susunan panitia tidak dapat diubah setelah sidang selesai atau dibatalkan."})
    membership = Membership.objects.active().filter(
        id=membership_id, organization=session.organization, status=Membership.Status.ACTIVE,
    ).select_related("user").first()
    if membership is None:
        raise ValidationError({"membership_id": "Anggota institusi aktif tidak ditemukan."})
    member = AcademicYudisiumCommitteeMember(
        organization=session.organization, session=session, membership=membership,
        role=role, added_by=added_by,
    )
    member.full_clean()
    member.save()
    return member


@transaction.atomic
def update_yudisium_attendance(*, session, committee_member_id, attendance, note, updated_by):
    session = AcademicYudisiumSession.objects.select_for_update().get(pk=session.pk)
    if session.status != AcademicYudisiumSession.Status.SCHEDULED:
        raise ValidationError({"session": "Kehadiran hanya dapat diperbarui pada sidang terjadwal."})
    member = AcademicYudisiumCommitteeMember.objects.select_for_update().filter(
        id=committee_member_id, session=session, organization=session.organization,
        deleted_at__isnull=True,
    ).first()
    if member is None:
        raise ValidationError({"committee_member_id": "Anggota panitia tidak ditemukan."})
    member.attendance = attendance
    member.attendance_note = note.strip()
    member.attendance_updated_by = updated_by
    member.attendance_updated_at = timezone.now()
    member.full_clean()
    member.save(update_fields=(
        "attendance", "attendance_note", "attendance_updated_by",
        "attendance_updated_at", "updated_at",
    ))
    return member


@transaction.atomic
def update_yudisium_session(*, session, actor, payload):
    session = AcademicYudisiumSession.objects.select_for_update().get(pk=session.pk)
    if session.status in (AcademicYudisiumSession.Status.COMPLETED, AcademicYudisiumSession.Status.CANCELLED):
        raise ValidationError({"status": "Sidang yang sudah selesai atau dibatalkan tidak dapat diubah."})
    for field in ("title", "location", "meeting_url", "minutes"):
        if field in payload:
            setattr(session, field, str(payload[field] or "").strip())
    if "scheduled_at" in payload:
        session.scheduled_at = payload["scheduled_at"]
    if "quorum_required" in payload:
        session.quorum_required = payload["quorum_required"]
    next_status = payload.get("status", session.status)
    if next_status not in (
        AcademicYudisiumSession.Status.SCHEDULED,
        AcademicYudisiumSession.Status.CANCELLED,
        AcademicYudisiumSession.Status.COMPLETED,
    ):
        raise ValidationError({"status": "Status tujuan tidak valid."})
    if next_status == AcademicYudisiumSession.Status.COMPLETED:
        session.status = next_status
        session.completed_at = timezone.now()
        session.completed_by = actor
    elif next_status == AcademicYudisiumSession.Status.CANCELLED:
        session.status = next_status
    else:
        session.status = next_status
    session.full_clean()
    session.save()
    return session
