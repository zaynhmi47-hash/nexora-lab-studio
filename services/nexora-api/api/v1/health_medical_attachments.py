from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.health.models import MedicalRecordAttachment
from apps.health.services.attachments import (
    AttachmentIntegrityError,
    create_medical_attachment,
    delete_medical_attachment,
    download_medical_attachment,
    get_accessible_attachment,
    list_record_attachments,
)
from apps.health.services.medical_records import get_accessible_record
from apps.identity.authentication import FirebaseIdentityAuthentication
from infrastructure.common.exceptions import InfrastructureError


def serialize_attachment(attachment):
    return {
        "id": str(attachment.pk),
        "recordId": str(attachment.record_id),
        "filename": attachment.original_filename,
        "contentType": attachment.content_type,
        "sizeBytes": attachment.size_bytes,
        "checksumSha256": attachment.checksum_sha256,
        "scanStatus": attachment.scan_status,
        "scannedAt": attachment.scanned_at.isoformat() if attachment.scanned_at else None,
        "createdAt": attachment.created_at.isoformat(),
    }


class HealthMedicalRecordAttachmentListCreateView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, profile_id, record_id):
        record = get_accessible_record(
            actor=request.user, profile_id=profile_id, record_id=record_id, scope="records.read",
        )
        items = list_record_attachments(actor=request.user, record=record)
        return Response({"data": [serialize_attachment(item) for item in items]})

    def post(self, request, profile_id, record_id):
        record = get_accessible_record(
            actor=request.user, profile_id=profile_id, record_id=record_id, scope="records.write",
        )
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise ValidationError({"file": "A document file is required."})
        try:
            attachment = create_medical_attachment(
                actor=request.user, record=record, uploaded_file=uploaded_file,
            )
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise ValidationError(detail) from exc
        except InfrastructureError:
            return Response(
                {"detail": "Private document storage is not available.", "code": "HEALTH_STORAGE_UNAVAILABLE"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"data": serialize_attachment(attachment)}, status=status.HTTP_201_CREATED)


class HealthMedicalAttachmentDownloadView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, profile_id, attachment_id):
        attachment = get_accessible_attachment(
            actor=request.user, profile_id=profile_id, attachment_id=attachment_id,
        )
        if attachment.scan_status in {MedicalRecordAttachment.ScanStatus.PENDING, MedicalRecordAttachment.ScanStatus.SCANNING}:
            return Response(
                {"detail": "Document is awaiting security scanning.", "code": "ATTACHMENT_SCAN_PENDING"},
                status=status.HTTP_409_CONFLICT,
            )
        if attachment.scan_status != MedicalRecordAttachment.ScanStatus.CLEAN:
            raise PermissionDenied("Quarantined documents cannot be downloaded.")
        try:
            content = download_medical_attachment(actor=request.user, attachment=attachment)
        except AttachmentIntegrityError:
            return Response(
                {"detail": "Document integrity verification failed; the attachment was quarantined.", "code": "ATTACHMENT_INTEGRITY_FAILED"},
                status=status.HTTP_409_CONFLICT,
            )
        except InfrastructureError:
            return Response(
                {"detail": "Private document storage is not available.", "code": "HEALTH_STORAGE_UNAVAILABLE"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        response = HttpResponse(content, content_type=attachment.content_type)
        response["Content-Disposition"] = content_disposition_header(
            as_attachment=True, filename=attachment.original_filename,
        )
        response["Cache-Control"] = "private, no-store, max-age=0"
        response["Pragma"] = "no-cache"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class HealthMedicalAttachmentDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, profile_id, attachment_id):
        attachment = get_accessible_attachment(
            actor=request.user, profile_id=profile_id, attachment_id=attachment_id,
            scope="records.write",
        )
        purged = delete_medical_attachment(actor=request.user, attachment=attachment)
        return Response(
            status=status.HTTP_204_NO_CONTENT if purged else status.HTTP_202_ACCEPTED,
        )
