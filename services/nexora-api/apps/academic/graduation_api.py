from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.graduation_services import build_student_graduation_readiness
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class AcademicStudentGraduationReadinessView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership = Membership.objects.active().filter(
            organization=organization, user=request.user,
            status=Membership.Status.ACTIVE,
        ).first()
        if membership is None:
            raise NotFound("Active organization membership not found.")
        return success_response(
            build_student_graduation_readiness(organization=organization, membership=membership)
        )
