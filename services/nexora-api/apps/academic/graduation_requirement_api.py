from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.models import (
    AcademicCohort,
    AcademicGraduationRequirement,
    AcademicGraduationRequirementEvidence,
    AcademicEnrollment,
)
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class GraduationRequirementInputSerializer(serializers.Serializer):
    key = serializers.RegexField(r"^[a-z0-9][a-z0-9_-]{1,47}$")
    requirement_type = serializers.ChoiceField(choices=AcademicGraduationRequirement.RequirementType.choices)
    label = serializers.CharField(max_length=120)
    description = serializers.CharField(required=False, allow_blank=True)
    is_mandatory = serializers.BooleanField(default=True)
    sort_order = serializers.IntegerField(min_value=0, max_value=999, required=False, default=0)


class GraduationEvidenceInputSerializer(serializers.Serializer):
    requirement_id = serializers.UUIDField()
    evidence_reference = serializers.CharField(max_length=500, trim_whitespace=True)
    submission_note = serializers.CharField(required=False, allow_blank=True, default="")


class GraduationEvidenceReviewInputSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("verified", "rejected"))
    reviewer_note = serializers.CharField(required=False, allow_blank=True, default="")


def _organization(organization_id):
    item = Organization.objects.active().filter(
        id=organization_id, status=Organization.Status.ACTIVE,
    ).first()
    if item is None:
        raise NotFound("Organization not found.")
    return item


def _requirement_payload(item):
    return {
        "id": str(item.pk), "key": item.key, "requirement_type": item.requirement_type,
        "label": item.label, "description": item.description,
        "is_mandatory": item.is_mandatory, "is_active": item.is_active,
        "sort_order": item.sort_order,
    }


class AcademicGraduationRequirementListCreateView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]

    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method == "POST" else "academic.read"
        return super().get_permissions()

    def get(self, request, organization_id, cohort_id):
        organization = _organization(organization_id)
        cohort = AcademicCohort.objects.active().filter(
            id=cohort_id, organization=organization,
        ).first()
        if cohort is None:
            raise NotFound("Academic cohort not found.")
        items = AcademicGraduationRequirement.objects.active().filter(
            organization=organization, cohort=cohort,
        )
        return success_response([_requirement_payload(item) for item in items])

    @transaction.atomic
    def post(self, request, organization_id, cohort_id):
        organization = _organization(organization_id)
        cohort = AcademicCohort.objects.active().select_for_update().filter(
            id=cohort_id, organization=organization,
        ).first()
        if cohort is None:
            raise NotFound("Academic cohort not found.")
        serializer = GraduationRequirementInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = AcademicGraduationRequirement(
            organization=organization, cohort=cohort, **serializer.validated_data,
        )
        try:
            item.full_clean()
            item.save()
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            ) from exc
        except IntegrityError as exc:
            raise ValidationError({"key": "Kunci persyaratan sudah digunakan pada angkatan ini."}) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user,
            metadata={
                "organization_id": str(organization.pk), "action": "graduation_requirement_created",
                "resource": "academic_graduation_requirement", "resource_id": str(item.pk),
                "cohort_id": str(cohort.pk), "requirement_type": item.requirement_type,
                "is_mandatory": item.is_mandatory,
            },
        )
        return success_response(_requirement_payload(item), status=201)


class AcademicGraduationEvidenceView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, membership_id):
        organization = _organization(organization_id)
        membership = Membership.objects.active().filter(
            id=membership_id, organization=organization,
        ).first()
        if membership is None:
            raise NotFound("Student membership not found.")
        records = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization, membership=membership, deleted_at__isnull=True,
        ).select_related("requirement", "submitted_by", "reviewed_by").order_by(
            "requirement__sort_order", "-version",
        )
        latest = {}
        for record in records:
            latest.setdefault(str(record.requirement_id), {
                "id": str(record.pk), "requirement_id": str(record.requirement_id),
                "requirement_label": record.requirement.label, "version": record.version,
                "status": record.status, "submission_note": record.submission_note,
                "reviewer_note": record.reviewer_note, "submitted_at": record.submitted_at.isoformat(),
                "reviewed_at": record.reviewed_at.isoformat() if record.reviewed_at else None,
                "filename": record.evidence_filename,
                "size_bytes": record.evidence_size_bytes,
                "content_type": record.evidence_content_type,
                "download_path": (\n                    f"/api/v1/organizations/{organization.pk}/academic/graduation-evidence/{record.pk}/download/"\n                    if record.storage_provider else None\n                ),
            })
        return success_response(list(latest.values()))

    @transaction.atomic
    def post(self, request, organization_id, membership_id):
        organization = _organization(organization_id)
        membership = Membership.objects.active().select_for_update().filter(
            id=membership_id, organization=organization, status=Membership.Status.ACTIVE,
        ).first()
        if membership is None:
            raise NotFound("Active student membership not found.")
        serializer = GraduationEvidenceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        requirement = AcademicGraduationRequirement.objects.active().filter(
            id=payload["requirement_id"], organization=organization, is_active=True,
        ).first()
        if requirement is None:
            raise NotFound("Active graduation requirement not found.")
        enrolled = AcademicEnrollment.objects.active().filter(
            organization=organization, membership=membership,
            role=AcademicEnrollment.Role.STUDENT, status=AcademicEnrollment.Status.ACTIVE,
            classroom__cohort=requirement.cohort,
        ).exists()
        if not enrolled:
            raise ValidationError({"membership_id": "Mahasiswa tidak memiliki pendaftaran aktif pada angkatan persyaratan ini."})
        latest = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization, membership=membership, requirement=requirement,
            deleted_at__isnull=True,
        ).order_by("-version").first()
        record = AcademicGraduationRequirementEvidence(
            organization=organization, membership=membership, requirement=requirement,
            version=(latest.version if latest else 0) + 1,
            status=AcademicGraduationRequirementEvidence.Status.PENDING,
            evidence_reference=payload["evidence_reference"],
            submission_note=payload.get("submission_note", ""),
            submitted_by=request.user, submitted_at=timezone.now(),
        )
        try:
            record.full_clean()
            record.save()
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            ) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user,
            metadata={
                "organization_id": str(organization.pk), "action": "graduation_evidence_submitted",
                "resource": "academic_graduation_requirement_evidence", "resource_id": str(record.pk),
                "membership_id": str(membership.pk), "requirement_id": str(requirement.pk),
                "version": record.version, "status": record.status,
            },
        )
        return success_response({
            "id": str(record.pk), "requirement_id": str(requirement.pk),
            "version": record.version, "status": record.status,
        }, status=201)


class AcademicGraduationEvidenceReviewView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    @transaction.atomic
    def post(self, request, organization_id, evidence_id):
        organization = _organization(organization_id)
        source = AcademicGraduationRequirementEvidence.objects.select_for_update().filter(
            id=evidence_id, organization=organization, deleted_at__isnull=True,
        ).first()
        if source is None:
            raise NotFound("Graduation evidence record not found.")
        Membership.objects.select_for_update().get(pk=source.membership_id, organization=organization)
        latest = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization, membership=source.membership,
            requirement=source.requirement, deleted_at__isnull=True,
        ).order_by("-version").first()
        if latest is None or latest.pk != source.pk:
            raise ValidationError({"evidence": "Bukti ini sudah digantikan oleh pengajuan yang lebih baru."})
        if source.status != AcademicGraduationRequirementEvidence.Status.PENDING:
            raise ValidationError({"status": "Hanya bukti pending terbaru yang dapat ditinjau."})
        serializer = GraduationEvidenceReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        reviewed = AcademicGraduationRequirementEvidence(
            organization=source.organization, requirement=source.requirement,
            membership=source.membership, version=source.version + 1,
            status=decision, evidence_reference=source.evidence_reference,
            storage_provider=source.storage_provider,
            evidence_filename=source.evidence_filename,
            evidence_content_type=source.evidence_content_type,
            evidence_size_bytes=source.evidence_size_bytes,
            evidence_checksum=source.evidence_checksum,
            submission_note=source.submission_note,
            reviewer_note=serializer.validated_data.get("reviewer_note", ""),
            submitted_by=source.submitted_by, reviewed_by=request.user,
            submitted_at=source.submitted_at, reviewed_at=timezone.now(),
        )
        try:
            reviewed.full_clean()
            reviewed.save()
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            ) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user,
            metadata={
                "organization_id": str(organization.pk), "action": "graduation_evidence_reviewed",
                "resource": "academic_graduation_requirement_evidence", "resource_id": str(reviewed.pk),
                "membership_id": str(reviewed.membership_id), "requirement_id": str(reviewed.requirement_id),
                "version": reviewed.version, "status": reviewed.status,
            },
        )
        return success_response({
            "id": str(reviewed.pk), "requirement_id": str(reviewed.requirement_id),
            "version": reviewed.version, "status": reviewed.status,
            "reviewed_at": reviewed.reviewed_at.isoformat(),
        }, status=201)
