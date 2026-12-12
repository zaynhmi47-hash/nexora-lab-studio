from django.core.exceptions import ValidationError

from apps.academic.models import (
    AcademicCohort,
    AcademicCourseCompletion,
    AcademicCurriculumCourse,
    AcademicEnrollment,
)


def build_student_progress(*, organization, membership):
    if membership.organization_id != organization.id or membership.status != "active":
        raise ValidationError({"membership": "Keanggotaan aktif pada institusi ini diperlukan."})

    cohort_ids = list(
        AcademicEnrollment.objects.active().filter(
            organization=organization,
            membership=membership,
            role=AcademicEnrollment.Role.STUDENT,
            status=AcademicEnrollment.Status.ACTIVE,
            classroom__cohort__isnull=False,
            classroom__cohort__is_active=True,
        ).values_list("classroom__cohort_id", flat=True).distinct()
    )
    if len(cohort_ids) != 1:
        raise ValidationError({
            "cohort": "Progres kelulusan memerlukan tepat satu angkatan aktif yang terhubung ke kelas mahasiswa."
        })

    cohort = AcademicCohort.objects.active().select_related(
        "program", "curriculum_version",
    ).filter(
        id=cohort_ids[0], organization=organization, is_active=True,
    ).first()
    if cohort is None:
        raise ValidationError({"cohort": "Angkatan aktif tidak ditemukan."})

    entries = list(AcademicCurriculumCourse.objects.active().filter(
        organization=organization,
        program=cohort.program,
        curriculum_version=cohort.curriculum_version.code,
        is_active=True,
    ).select_related("course").order_by("recommended_term", "course__code"))
    course_ids = [entry.course_id for entry in entries]
    verified_ids = set(AcademicCourseCompletion.objects.active().filter(
        organization=organization,
        membership=membership,
        course_id__in=course_ids,
        status=AcademicCourseCompletion.Status.VERIFIED,
    ).values_list("course_id", flat=True))

    required = [entry for entry in entries if entry.requirement == AcademicCurriculumCourse.Requirement.REQUIRED]
    elective = [entry for entry in entries if entry.requirement == AcademicCurriculumCourse.Requirement.ELECTIVE]
    required_credits = sum(entry.credit_units for entry in required)
    elective_credits = sum(entry.credit_units for entry in elective)
    completed_required = [entry for entry in required if entry.course_id in verified_ids]
    completed_elective = [entry for entry in elective if entry.course_id in verified_ids]
    completed_required_credits = sum(entry.credit_units for entry in completed_required)
    completed_elective_credits = sum(entry.credit_units for entry in completed_elective)
    total_credits = required_credits + elective_credits
    completed_credits = completed_required_credits + completed_elective_credits

    return {
        "cohort": {
            "id": str(cohort.pk),
            "code": cohort.code,
            "admission_year": cohort.admission_year,
            "program_code": cohort.program.code,
            "program_name": cohort.program.name,
            "curriculum_code": cohort.curriculum_version.code,
            "curriculum_title": cohort.curriculum_version.title,
        },
        "summary": {
            "total_course_count": len(entries),
            "completed_course_count": len(completed_required) + len(completed_elective),
            "total_credit_units": total_credits,
            "completed_credit_units": completed_credits,
            "remaining_credit_units": max(total_credits - completed_credits, 0),
            "completion_percent": round((completed_credits / total_credits) * 100, 1) if total_credits else 0,
            "required_total_credit_units": required_credits,
            "required_completed_credit_units": completed_required_credits,
            "elective_total_credit_units": elective_credits,
            "elective_completed_credit_units": completed_elective_credits,
        },
        "courses": [{
            "course_id": str(entry.course_id),
            "course_code": entry.course.code,
            "course_name": entry.course.name,
            "credit_units": entry.credit_units,
            "recommended_term": entry.recommended_term,
            "requirement": entry.requirement,
            "status": "completed" if entry.course_id in verified_ids else "not_completed",
        } for entry in entries],
        "source": "verified_academic_course_completions",
    }
