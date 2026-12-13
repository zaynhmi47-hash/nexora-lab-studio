from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import FileResponse
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.issued_document_services import (
    issue_official_document,
    render_official_transcript_pdf,
    revoke_official_document,
    verify_official_document,
)
from apps.academic.models import AcademicIssuedDocument
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class AcademicStudentDocumentsView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id):
        organization = Organization.objects.active().filter(id=organization_id).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership = Membership.objects.active().filter(
            organization=organization, user=request.user, status=Membership.Status.ACTIVE,
        ).first()
        if membership is None:
            raise NotFound("Active student membership not found.")
        documents = AcademicIssuedDocument.objects.filter(
            organization=organization, membership=membership,
        ).order_by("-issued_at")
        return success_response([{
            "id": str(item.pk), "document_type": item.document_type,
            "serial_number": item.serial_number, "status": item.status,
            "issued_at": item.issued_at.isoformat(),
            "download_url": request.build_absolute_uri(reverse(
                "academic-student-document-download",
                kwargs={"organization_id": organization.pk, "document_id": item.pk},
            )),
            "verification_url": request.build_absolute_uri(reverse(
                "academic-document-public-verification", kwargs={"token": item.public_token},
            )),
        } for item in documents])


class AcademicDocumentIssueView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def post(self, request, organization_id):
        organization = Organization.objects.active().filter(id=organization_id).first()
        if organization is None:
            raise NotFound("Organization not found.")
        membership_id = request.data.get("membership_id")
        if not membership_id:
            raise ValidationError({"membership_id": "Recipient membership is required."})
        membership = Membership.objects.active().filter(
            id=membership_id, organization=organization, status=Membership.Status.ACTIVE,
        ).select_related("user").first()
        if membership is None:
            raise NotFound("Active recipient membership not found.")
        try:
            document = issue_official_document(
                organization=organization, membership=membership, issued_by=request.user,
                document_type=str(request.data.get("document_type", AcademicIssuedDocument.DocumentType.TRANSCRIPT)),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        return success_response({
            "id": str(document.pk), "serial_number": document.serial_number,
            "status": document.status, "issued_at": document.issued_at.isoformat(),
            "content_hash": document.content_hash,
        }, status=201)


class AcademicStudentDocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id, document_id):
        document = AcademicIssuedDocument.objects.filter(
            id=document_id, organization_id=organization_id,
            membership__user=request.user, membership__status=Membership.Status.ACTIVE,
        ).first()
        if document is None:
            raise NotFound("Document not found.")
        if document.status != AcademicIssuedDocument.Status.ISSUED:
            raise NotFound("Document is no longer available for download.")
        verification_url = request.build_absolute_uri(reverse(
            "academic-document-public-verification", kwargs={"token": document.public_token},
        ))
        try:
            pdf = render_official_transcript_pdf(document=document, verification_url=verification_url)
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        response = FileResponse(pdf, as_attachment=True, filename=f"{document.serial_number}.pdf")
        response["Content-Type"] = "application/pdf"
        response["Cache-Control"] = "private, no-store"
        return response


class AcademicDocumentRevokeView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def post(self, request, organization_id, document_id):
        document = AcademicIssuedDocument.objects.filter(
            id=document_id, organization_id=organization_id,
        ).first()
        if document is None:
            raise NotFound("Document not found.")
        try:
            document = revoke_official_document(
                document=document, revoked_by=request.user,
                reason=str(request.data.get("reason", "")),
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages) from exc
        return success_response({"id": str(document.pk), "status": document.status})


class AcademicPublicDocumentVerificationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, token):
        result = verify_official_document(token=token)
        if result is None:
            raise NotFound("Document verification record not found.")
        return Response(result)
