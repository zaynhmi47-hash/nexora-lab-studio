from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.grade_scale_services import configure_grade_scale
from apps.academic.models import AcademicGradeScale, AcademicProgram
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Organization


class GradeScaleBandInputSerializer(serializers.Serializer):
    minimum_score = serializers.DecimalField(max_digits=7, decimal_places=2)
    maximum_score = serializers.DecimalField(max_digits=7, decimal_places=2)
    grade_letter = serializers.CharField(max_length=5)
    grade_point = serializers.DecimalField(max_digits=4, decimal_places=2)
    is_passing = serializers.BooleanField(required=False, default=True)


class GradeScaleInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    minimum_score = serializers.DecimalField(max_digits=7, decimal_places=2, default=0)
    maximum_score = serializers.DecimalField(max_digits=7, decimal_places=2, default=100)
    repeat_attempt_policy = serializers.ChoiceField(choices=AcademicGradeScale.RepeatAttemptPolicy.choices)
    bands = GradeScaleBandInputSerializer(many=True, allow_empty=False)


class AcademicProgramGradeScaleView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]

    def get_permissions(self):
        self.required_permission = "academic.manage" if self.request.method == "PUT" else "academic.read"
        return super().get_permissions()

    def _context(self, organization_id, program_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        program = AcademicProgram.objects.active().filter(
            id=program_id, organization=organization,
        ).first()
        if program is None:
            raise NotFound("Academic program not found.")
        return organization, program

    def get(self, request, organization_id, program_id):
        organization, program = self._context(organization_id, program_id)
        scale = AcademicGradeScale.objects.filter(
            organization=organization, program=program, is_active=True, deleted_at__isnull=True,
        ).prefetch_related("bands").first()
        if scale is None:
            return success_response(None)
        return success_response({
            "id": str(scale.pk), "title": scale.title, "version": scale.version,
            "minimum_score": str(scale.minimum_score), "maximum_score": str(scale.maximum_score),
            "repeat_attempt_policy": scale.repeat_attempt_policy,
            "bands": [{
                "minimum_score": str(b.minimum_score), "maximum_score": str(b.maximum_score),
                "grade_letter": b.grade_letter, "grade_point": str(b.grade_point),
                "is_passing": b.is_passing,
            } for b in scale.bands.all()],
        })

    def put(self, request, organization_id, program_id):
        organization, program = self._context(organization_id, program_id)
        serializer = GradeScaleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            scale = configure_grade_scale(
                organization=organization, program=program, **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict) from exc
            raise ValidationError({"detail": exc.messages}) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user,
            metadata={"organization_id": str(organization.pk), "action": "configured",
                      "resource": "grade_scale", "resource_id": str(scale.pk),
                      "program_id": str(program.pk), "version": scale.version},
        )
        return success_response({
            "id": str(scale.pk), "title": scale.title, "version": scale.version,
            "repeat_attempt_policy": scale.repeat_attempt_policy,
            "bands": scale.bands.count(),
        }, status=201)
