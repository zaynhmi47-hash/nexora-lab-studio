from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.graduation_storage import (
    create_graduation_evidence_access, download_graduation_evidence,
    upload_graduation_evidence,
)
from apps.academic.models import (
    AcademicCohort, AcademicEnrollment, AcademicGraduationRequirement,
    AcademicGraduationRequirementEvidence,
)
from apps.control_plane.audit import record_control_plane_audit
from apps.core.api.response import success_response
from apps.organizations.models import Membership, Organization


class GraduationEvidenceStorageUnavailable(APIException):
    status_code = 503
    default_detail = "Penyimpanan bukti privat tidak tersedia. Coba lagi nanti."
    default_code = "graduation_evidence_storage_unavailable"


class AcademicStudentGraduationEvidenceView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    parser_classes = [MultiPartParser, FormParser]
    required_permission = "academic.read"

    def _context(self, request, organization_id):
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
            raise NotFound("Active student membership not found.")
        cohort_ids = list(AcademicEnrollment.objects.active().filter(
            organization=organization, membership=membership,
            role=AcademicEnrollment.Role.STUDENT,
            status=AcademicEnrollment.Status.ACTIVE,
            classroom__cohort__isnull=False,
            classroom__cohort__is_active=True,
        ).values_list("classroom__cohort_id", flat=True).distinct())
        if len(cohort_ids) != 1:
            raise ValidationError({"cohort": "Pengajuan bukti memerlukan tepat satu angkatan aktif."})
        cohort = AcademicCohort.objects.active().filter(
            id=cohort_ids[0], organization=organization, is_active=True,
        ).first()
        if cohort is None:
            raise NotFound("Active academic cohort not found.")
        return organization, membership, cohort

    def get(self, request, organization_id):
        organization, membership, cohort = self._context(request, organization_id)
        requirements = AcademicGraduationRequirement.objects.active().filter(
            organization=organization, cohort=cohort, is_active=True,
        )
        records = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization, membership=membership,
            requirement__in=requirements, deleted_at__isnull=True,
        ).select_related("requirement").order_by("requirement_id", "-version")
        latest = {}
        for record in records:
            latest.setdefault(record.requirement_id, record)
        return success_response([{
            "id": str(item.pk),
            "key": item.key,
            "label": item.label,
            "description": item.description,
            "requirement_type": item.requirement_type,
            "is_mandatory": item.is_mandatory,
            "evidence": None if item.pk not in latest else {
                "id": str(latest[item.pk].pk),
                "version": latest[item.pk].version,
                "status": latest[item.pk].status,
                "filename": latest[item.pk].evidence_filename,
                "size_bytes": latest[item.pk].evidence_size_bytes,
                "content_type": latest[item.pk].evidence_content_type,
                "submitted_at": latest[item.pk].submitted_at.isoformat(),
                "reviewer_note": latest[item.pk].reviewer_note,
                "download_path": (
                    f"/api/v1/organizations/{organization.pk}/academic/student/graduation-evidence/"
                    f"{latest[item.pk].pk}/download/"
                    if latest[item.pk].storage_provider else None
                ),
            },
        } for item in requirements])

    @transaction.atomic
    def post(self, request, organization_id):
        organization, membership, cohort = self._context(request, organization_id)
        membership = Membership.objects.select_for_update().get(pk=membership.pk)
        requirement_id = request.data.get("requirement_id")
        requirement = AcademicGraduationRequirement.objects.active().filter(
            id=requirement_id, organization=organization, cohort=cohort,
            is_active=True,
        ).first()
        if requirement is None:
            raise NotFound("Active graduation requirement not found in the student's cohort.")
        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise ValidationError({"file": "File bukti wajib dilampirkan."})
        note = str(request.data.get("submission_note", "")).strip()
        latest = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization, membership=membership,
            requirement=requirement, deleted_at__isnull=True,
        ).order_by("-version").first()
        if latest and latest.status != AcademicGraduationRequirementEvidence.Status.REJECTED:
            raise ValidationError({
                "requirement_id": "Bukti yang masih menunggu review atau sudah terverifikasi tidak dapat diganti."
            })
        try:
            stored = upload_graduation_evidence(
                organization=organization, membership=membership,
                requirement=requirement, uploaded_file=uploaded_file,
            )
        except ValueError as exc:
            raise ValidationError({"file": str(exc)}) from exc
        except Exception as exc:
            raise ValidationError({"storage": "Penyimpanan bukti privat tidak tersedia. Coba lagi nanti."}) from exc

        record = AcademicGraduationRequirementEvidence(
            organization=organization, membership=membership,
            requirement=requirement, version=(latest.version if latest else 0) + 1,
            status=AcademicGraduationRequirementEvidence.Status.PENDING,
            evidence_reference=stored["reference"],
            storage_provider=stored["provider"],
            evidence_filename=stored["filename"],
            evidence_content_type=stored["content_type"],
            evidence_size_bytes=stored["size_bytes"],
            evidence_checksum=stored["checksum"],
            submission_note=note,
            submitted_by=request.user, submitted_at=timezone.now(),
        )
        try:
            record.full_clean()
            record.save()
        except (DjangoValidationError, IntegrityError) as exc:
            try:
                from infrastructure.firebase.registry import FirebaseProviderRegistry
                FirebaseProviderRegistry().storage().delete(stored["object_reference"])
            except Exception:
                pass
            if isinstance(exc, DjangoValidationError):
                raise ValidationError(
                    exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
                ) from exc
            raise ValidationError({"evidence": "Pengajuan bukti tidak dapat disimpan. Silakan ulangi."}) from exc
        record_control_plane_audit(
            event_type="ACADEMIC_RESOURCE_CHANGED", actor=request.user,
            metadata={
                "organization_id": str(organization.pk),
                "action": "student_graduation_evidence_uploaded",
                "resource": "academic_graduation_requirement_evidence",
                "resource_id": str(record.pk), "membership_id": str(membership.pk),
                "requirement_id": str(requirement.pk), "version": record.version,
                "storage_provider": record.storage_provider,
            },
        )
        return success_response({
            "id": str(record.pk), "requirement_id": str(requirement.pk),
            "version": record.version, "status": record.status,
            "filename": record.evidence_filename, "size_bytes": record.evidence_size_bytes,
        }, status=201)


class AcademicStudentGraduationEvidenceDownloadView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id, evidence_id):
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
            raise NotFound("Active student membership not found.")
        evidence = AcademicGraduationRequirementEvidence.objects.filter(
            id=evidence_id, organization=organization, membership=membership,
            deleted_at__isnull=True,
        ).first()
        if evidence is None:
            raise NotFound("Graduation evidence not found.")
        try:
            content = download_graduation_evidence(evidence=evidence)
        except Exception as exc:
            raise NotFound("Private evidence file is unavailable.") from exc
        response = HttpResponse(content, content_type=evidence.evidence_content_type or "application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="{evidence.evidence_filename or "evidence"}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class AcademicStaffGraduationEvidenceDownloadView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, evidence_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        evidence = AcademicGraduationRequirementEvidence.objects.filter(
            id=evidence_id, organization=organization, deleted_at__isnull=True,
        ).first()
        if evidence is None:
            raise NotFound("Graduation evidence not found.")
        try:
            content = download_graduation_evidence(evidence=evidence)
        except Exception as exc:
            raise NotFound("Private evidence file is unavailable.") from exc
        response = HttpResponse(content, content_type=evidence.evidence_content_type or "application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="{evidence.evidence_filename or "evidence"}"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response



class AcademicStudentGraduationEvidenceAccessView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.read"

    def get(self, request, organization_id, evidence_id):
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
            raise NotFound("Active student membership not found.")
        evidence = AcademicGraduationRequirementEvidence.objects.filter(
            id=evidence_id, organization=organization, membership=membership,
            deleted_at__isnull=True,
        ).first()
        if evidence is None:
            raise NotFound("Graduation evidence not found.")
        try:
            return success_response(create_graduation_evidence_access(evidence=evidence))
        except Exception as exc:
            raise NotFound("Private evidence file is unavailable.") from exc


class AcademicStaffGraduationEvidenceAccessView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, evidence_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        evidence = AcademicGraduationRequirementEvidence.objects.filter(
            id=evidence_id, organization=organization, deleted_at__isnull=True,
        ).first()
        if evidence is None:
            raise NotFound("Graduation evidence not found.")
        try:
            return success_response(create_graduation_evidence_access(evidence=evidence))
        except Exception as exc:
            raise NotFound("Private evidence file is unavailable.") from exc
