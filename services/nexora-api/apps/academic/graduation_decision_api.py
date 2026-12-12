from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.graduation_decision_services import record_graduation_decision
from apps.academic.models import AcademicGraduationDecision
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class AcademicGraduationDecisionView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def post(self, request, organization_id, membership_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership = Membership.objects.active().filter(
            id=membership_id, organization=organization,
            status=Membership.Status.ACTIVE,
        ).select_related("user").first()
        if membership is None:
            raise NotFound("Active student membership not found.")
        decision = request.data.get("decision")
        if decision not in AcademicGraduationDecision.Decision.values:
            raise ValidationError({"decision": "Use approved or rejected."})
        try:
            record = record_graduation_decision(
                organization=organization,
                membership=membership,
                decided_by=request.user,
                decision=decision,
                reference_number=str(request.data.get("reference_number") or ""),
                reason=str(request.data.get("reason") or ""),
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            ) from exc
        return success_response({
            "id": str(record.pk),
            "membership_id": str(record.membership_id),
            "cohort_id": str(record.cohort_id),
            "version": record.version,
            "decision": record.decision,
            "reference_number": record.reference_number,
            "reason": record.reason,
            "decided_at": record.decided_at.isoformat(),
            "readiness_status": record.readiness_snapshot["status"],
        }, status=201)

    def get(self, request, organization_id, membership_id):
        organization = Organization.objects.active().filter(id=organization_id).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership = Membership.objects.active().filter(
            id=membership_id, organization=organization,
        ).first()
        if membership is None:
            raise NotFound("Student membership not found.")
        records = AcademicGraduationDecision.objects.filter(
            organization=organization, membership=membership,
            deleted_at__isnull=True,
        ).select_related("decided_by").order_by("-version")
        return success_response([{
            "id": str(record.pk),
            "version": record.version,
            "decision": record.decision,
            "reference_number": record.reference_number,
            "reason": record.reason,
            "decided_at": record.decided_at.isoformat(),
            "decided_by": record.decided_by.email,
            "readiness_status": record.readiness_snapshot.get("status"),
        } for record in records])
