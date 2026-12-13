from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.models import (
    AcademicYudisiumCommitteeMember, AcademicYudisiumSession,
)
from apps.academic.yudisium_services import (
    add_yudisium_committee_member, create_yudisium_session,
    serialize_yudisium_session, update_yudisium_attendance,
    update_yudisium_session,
)
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class YudisiumSessionInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    scheduled_at = serializers.DateTimeField()
    location = serializers.CharField(max_length=180, required=False, allow_blank=True, default="")
    meeting_url = serializers.URLField(max_length=500, required=False, allow_blank=True, default="")
    quorum_required = serializers.IntegerField(min_value=1, max_value=100, required=False, default=3)


def _organization(organization_id):
    organization = Organization.objects.active().filter(
        id=organization_id, status=Organization.Status.ACTIVE,
    ).first()
    if organization is None:
        raise NotFound("Organization not found.")
    return organization


def _session(organization, session_id):
    session = AcademicYudisiumSession.objects.filter(
        id=session_id, organization=organization, deleted_at__isnull=True,
    ).select_related("cohort__program").first()
    if session is None:
        raise NotFound("Yudisium session not found.")
    return session


def _audit(request, organization, action, session, extra=None):
    metadata = {
        "organization_id": str(organization.pk),
        "action": action,
        "resource": "academic_yudisium_session",
        "resource_id": str(session.pk),
        "cohort_id": str(session.cohort_id),
    }
    metadata.update(extra or {})
    record_control_plane_audit(
        event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user, metadata=metadata,
    )


class AcademicYudisiumSessionListCreateView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, cohort_id):
        organization = _organization(organization_id)
        sessions = AcademicYudisiumSession.objects.filter(
            organization=organization, cohort_id=cohort_id, deleted_at__isnull=True,
        ).select_related("cohort__program").order_by("-scheduled_at")
        return success_response([serialize_yudisium_session(item) for item in sessions])

    def post(self, request, organization_id, cohort_id):
        organization = _organization(organization_id)
        serializer = YudisiumSessionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session = create_yudisium_session(
                organization=organization, cohort_id=cohort_id, created_by=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        except IntegrityError as exc:
            raise ValidationError({"session": "Sidang tidak dapat dibuat dengan data tersebut."}) from exc
        _audit(request, organization, "yudisium_session_created", session)
        return success_response(serialize_yudisium_session(session), status=201)


class AcademicYudisiumSessionDetailView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, session_id):
        organization = _organization(organization_id)
        return success_response(serialize_yudisium_session(_session(organization, session_id)))

    def patch(self, request, organization_id, session_id):
        organization = _organization(organization_id)
        session = _session(organization, session_id)
        payload = {}
        for field in ("title", "location", "meeting_url", "minutes"):
            if field in request.data:
                payload[field] = request.data[field]
        if "scheduled_at" in request.data:
            parsed = parse_datetime(str(request.data["scheduled_at"]))
            if parsed is None:
                raise ValidationError({"scheduled_at": "Gunakan tanggal dan waktu ISO-8601."})
            payload["scheduled_at"] = parsed
        if "quorum_required" in request.data:
            try:
                payload["quorum_required"] = int(request.data["quorum_required"])
            except (TypeError, ValueError) as exc:
                raise ValidationError({"quorum_required": "Kuorum harus berupa bilangan bulat."}) from exc
        if "status" in request.data:
            payload["status"] = request.data["status"]
        try:
            session = update_yudisium_session(session=session, actor=request.user, payload=payload)
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        _audit(request, organization, "yudisium_session_updated", session, {"status": session.status})
        return success_response(serialize_yudisium_session(session))


class AcademicYudisiumCommitteeView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, session_id):
        organization = _organization(organization_id)
        session = _session(organization, session_id)
        return success_response(serialize_yudisium_session(session)["committee"])

    def post(self, request, organization_id, session_id):
        organization = _organization(organization_id)
        session = _session(organization, session_id)
        membership_id = request.data.get("membership_id")
        member_email = str(request.data.get("email") or "").strip().lower()
        if not membership_id and member_email:
            membership = Membership.objects.active().filter(
                organization=organization, status=Membership.Status.ACTIVE,
                user__email__iexact=member_email,
            ).first()
            membership_id = membership.pk if membership else None
        role = request.data.get("role", AcademicYudisiumCommitteeMember.Role.MEMBER)
        if not membership_id:
            raise ValidationError({"email": "Masukkan email anggota aktif institusi atau membership_id yang valid."})
        if role not in AcademicYudisiumCommitteeMember.Role.values:
            raise ValidationError({"role": "Gunakan chair, secretary, atau member."})
        try:
            member = add_yudisium_committee_member(
                session=session, membership_id=membership_id, role=role, added_by=request.user,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        except IntegrityError as exc:
            raise ValidationError({"committee": "Anggota atau jabatan ketua/sekretaris sudah terdaftar."}) from exc
        _audit(request, organization, "yudisium_committee_member_added", session, {
            "membership_id": str(member.membership_id), "committee_role": member.role,
        })
        return success_response({
            "id": str(member.pk), "membership_id": str(member.membership_id),
            "email": member.membership.user.email, "role": member.role,
            "attendance": member.attendance,
        }, status=201)


class AcademicYudisiumAttendanceView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def patch(self, request, organization_id, session_id, committee_member_id):
        organization = _organization(organization_id)
        session = _session(organization, session_id)
        attendance = request.data.get("attendance")
        if attendance not in AcademicYudisiumCommitteeMember.Attendance.values:
            raise ValidationError({"attendance": "Gunakan pending, present, atau absent."})
        try:
            member = update_yudisium_attendance(
                session=session, committee_member_id=committee_member_id,
                attendance=attendance, note=str(request.data.get("attendance_note") or ""),
                updated_by=request.user,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        _audit(request, organization, "yudisium_committee_attendance_updated", session, {
            "committee_member_id": str(member.pk), "attendance": member.attendance,
        })
        return success_response(serialize_yudisium_session(session))
