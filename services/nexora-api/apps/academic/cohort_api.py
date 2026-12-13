from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.models import AcademicCohort, AcademicCurriculumVersion, AcademicProgram
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Organization


class CohortInputSerializer(serializers.Serializer):
    program_id = serializers.UUIDField()
    curriculum_version_id = serializers.UUIDField()
    admission_year = serializers.IntegerField(min_value=2000, max_value=2200)
    code = serializers.RegexField(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)


def _organization(organization_id):
    organization = Organization.objects.active().filter(
        id=organization_id, status=Organization.Status.ACTIVE,
    ).first()
    if organization is None:
        raise NotFound("Organization not found.")
    return organization


def _payload(cohort):
    return {
        "id": str(cohort.pk),
        "organization_id": str(cohort.organization_id),
        "program_id": str(cohort.program_id),
        "program_code": cohort.program.code,
        "program_name": cohort.program.name,
        "curriculum_version_id": str(cohort.curriculum_version_id),
        "curriculum_code": cohort.curriculum_version.code,
        "curriculum_title": cohort.curriculum_version.title,
        "admission_year": cohort.admission_year,
        "code": cohort.code,
        "name": cohort.name,
        "is_active": cohort.is_active,
        "student_count": cohort.classrooms.filter(
            deleted_at__isnull=True,
            enrollments__deleted_at__isnull=True,
            enrollments__role="student",
            enrollments__status="active",
        ).values("enrollments__membership_id").distinct().count(),
    }


class AcademicCohortListCreateView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method == "POST" else "academic.read"
        return super().get_permissions()

    def get(self, request, organization_id):
        organization = _organization(organization_id)
        cohorts = AcademicCohort.objects.active().filter(
            organization=organization,
        ).select_related("program", "curriculum_version")
        return success_response([_payload(item) for item in cohorts])

    @transaction.atomic
    def post(self, request, organization_id):
        organization = _organization(organization_id)
        serializer = CohortInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        program = AcademicProgram.objects.active().filter(
            id=data["program_id"], organization=organization, is_active=True,
        ).first()
        if program is None:
            raise NotFound("Active academic program not found.")
        version = AcademicCurriculumVersion.objects.active().select_for_update().filter(
            id=data["curriculum_version_id"], organization=organization,
            program=program, status=AcademicCurriculumVersion.Status.PUBLISHED,
        ).first()
        if version is None:
            raise ValidationError({"curriculum_version_id": "Pilih versi kurikulum terpublikasi dari program yang sama."})
        cohort = AcademicCohort(
            organization=organization,
            program=program,
            curriculum_version=version,
            admission_year=data["admission_year"],
            code=data["code"],
            name=data.get("name", ""),
        )
        try:
            cohort.full_clean()
            cohort.save()
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}) from exc
        except IntegrityError as exc:
            raise ValidationError({"cohort": "Angkatan untuk program dan tahun masuk tersebut sudah ada."}) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED",
            actor=request.user,
            metadata={
                "organization_id": str(organization.pk),
                "action": "cohort_created",
                "resource": "academic_cohort",
                "resource_id": str(cohort.pk),
                "program_id": str(program.pk),
                "curriculum_version_id": str(version.pk),
                "admission_year": cohort.admission_year,
            },
        )
        return success_response(_payload(cohort), status=201)
