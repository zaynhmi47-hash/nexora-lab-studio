from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.progress_services import build_student_progress
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class AcademicStudentProgressView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership = Membership.objects.active().filter(
            organization=organization,
            user=request.user,
            status=Membership.Status.ACTIVE,
        ).first()
        if membership is None:
            raise NotFound("Active student membership not found.")
        try:
            result = build_student_progress(organization=organization, membership=membership)
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
            ) from exc
        return success_response(result)
