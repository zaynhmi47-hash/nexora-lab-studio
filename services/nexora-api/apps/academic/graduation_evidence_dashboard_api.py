from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.api.permissions import NexoraPermission
from apps.academic.models import (
    AcademicCohort, AcademicEnrollment, AcademicGraduationRequirement,
    AcademicGraduationRequirementEvidence,
)
from apps.core.api.response import success_response
from apps.organizations.models import Organization


class AcademicGraduationEvidenceDashboardView(APIView):
    permission_classes = [IsAuthenticated, NexoraPermission]
    required_permission = "academic.manage"

    def get(self, request, organization_id, cohort_id):
        organization = Organization.objects.active().filter(
            id=organization_id, status=Organization.Status.ACTIVE,
        ).first()
        if organization is None:
            raise NotFound("Organization not found.")
        cohort = AcademicCohort.objects.active().filter(
            id=cohort_id, organization=organization, is_active=True,
        ).select_related("program", "curriculum_version").first()
        if cohort is None:
            raise NotFound("Academic cohort not found.")

        requirements = list(AcademicGraduationRequirement.objects.active().filter(
            organization=organization, cohort=cohort, is_active=True,
        ).order_by("sort_order", "label"))
        enrollments = AcademicEnrollment.objects.active().filter(
            organization=organization, classroom__cohort=cohort,
            role=AcademicEnrollment.Role.STUDENT,
            status=AcademicEnrollment.Status.ACTIVE,
            membership__status="active",
        ).select_related("membership__user").order_by("membership_id")
        students = {}
        for enrollment in enrollments:
            membership = enrollment.membership
            students.setdefault(str(membership.pk), {
                "membership_id": str(membership.pk),
                "email": membership.user.email,
                "evidence": {},
            })

        records = AcademicGraduationRequirementEvidence.objects.filter(
            organization=organization,
            membership_id__in=[item["membership_id"] for item in students.values()],
            requirement__in=requirements,
            deleted_at__isnull=True,
        ).select_related("requirement").order_by("membership_id", "requirement_id", "-version")
        for record in records:
            student = students.get(str(record.membership_id))
            if student is None or str(record.requirement_id) in student["evidence"]:
                continue
            student["evidence"][str(record.requirement_id)] = {
                "id": str(record.pk),
                "requirement_id": str(record.requirement_id),
                "requirement_label": record.requirement.label,
                "version": record.version,
                "status": record.status,
                "filename": record.evidence_filename,
                "size_bytes": record.evidence_size_bytes,
                "submitted_at": record.submitted_at.isoformat(),
                "reviewer_note": record.reviewer_note,
                "download_path": (
                    f"/api/v1/organizations/{organization.pk}/academic/graduation-evidence/{record.pk}/download/"
                    if record.storage_provider else None
                ),
            }

        rows = []
        for student in students.values():
            evidence = list(student["evidence"].values())
            verified = sum(item["status"] == "verified" for item in evidence)
            pending = sum(item["status"] == "pending" for item in evidence)
            rejected = sum(item["status"] == "rejected" for item in evidence)
            rows.append({
                "membership_id": student["membership_id"],
                "email": student["email"],
                "requirements_total": len(requirements),
                "evidence_submitted": len(evidence),
                "verified_count": verified,
                "pending_count": pending,
                "rejected_count": rejected,
                "missing_count": max(len(requirements) - len(evidence), 0),
                "evidence": evidence,
            })
        return success_response({
            "cohort": {
                "id": str(cohort.pk),
                "code": cohort.code,
                "admission_year": cohort.admission_year,
                "program_name": cohort.program.name,
            },
            "requirements": [{
                "id": str(item.pk), "key": item.key, "label": item.label,
                "requirement_type": item.requirement_type,
                "is_mandatory": item.is_mandatory,
            } for item in requirements],
            "summary": {
                "student_count": len(rows),
                "requirements_count": len(requirements),
                "pending_reviews": sum(item["pending_count"] for item in rows),
                "missing_submissions": sum(item["missing_count"] for item in rows),
            },
            "students": rows,
        })
