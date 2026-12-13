from django.core.exceptions import ValidationError

from apps.academic.models import (
    AcademicCohort,
    AcademicCourseCompletion,
    AcademicCurriculumCourse,
    AcademicEnrollment,
    AcademicGraduationPolicy,
    AcademicGraduationRequirement,
    AcademicGraduationRequirementEvidence,
)


def build_student_graduation_readiness(*, organization, membership):
    if membership.organization_id != organization.id or membership.status != "active":
        raise ValidationError({"membership": "Keanggotaan aktif pada institusi ini diperlukan."})

    cohort_ids = list(AcademicEnrollment.objects.active().filter(
        organization=organization,
        membership=membership,
        role=AcademicEnrollment.Role.STUDENT,
        status=AcademicEnrollment.Status.ACTIVE,
        classroom__cohort__isnull=False,
        classroom__cohort__is_active=True,
    ).values_list("classroom__cohort_id", flat=True).distinct())
    if len(cohort_ids) != 1:
        raise ValidationError({"cohort": "Pemeriksaan kelulusan memerlukan tepat satu angkatan aktif."})

    cohort = AcademicCohort.objects.active().select_related(
        "program", "curriculum_version",
    ).filter(id=cohort_ids[0], organization=organization, is_active=True).first()
    if cohort is None:
        raise ValidationError({"cohort": "Angkatan aktif tidak ditemukan."})

    entries = list(AcademicCurriculumCourse.objects.active().filter(
        organization=organization,
        program=cohort.program,
        curriculum_version=cohort.curriculum_version.code,
        is_active=True,
    ).select_related("course").order_by("recommended_term", "course__code"))
    verified_ids = set(AcademicCourseCompletion.objects.active().filter(
        organization=organization,
        membership=membership,
        course_id__in=[entry.course_id for entry in entries],
        status=AcademicCourseCompletion.Status.VERIFIED,
    ).values_list("course_id", flat=True))

    required = [entry for entry in entries if entry.requirement == AcademicCurriculumCourse.Requirement.REQUIRED]
    elective = [entry for entry in entries if entry.requirement == AcademicCurriculumCourse.Requirement.ELECTIVE]
    completed_required = [entry for entry in required if entry.course_id in verified_ids]
    completed_elective = [entry for entry in elective if entry.course_id in verified_ids]
    total_completed = sum(entry.credit_units for entry in completed_required + completed_elective)
    elective_completed = sum(entry.credit_units for entry in completed_elective)
    policy = AcademicGraduationPolicy.objects.active().filter(
        organization=organization, cohort=cohort, is_active=True,
    ).first()

    courses_missing = [{
        "course_code": entry.course.code,
        "course_name": entry.course.name,
        "credit_units": entry.credit_units,
        "recommended_term": entry.recommended_term,
    } for entry in required if entry.course_id not in verified_ids]

    checks = []
    blockers = []
    if policy is None:
        blockers.append("Kebijakan kelulusan untuk angkatan ini belum dikonfigurasi institusi.")
        checks.append({"key": "policy", "label": "Kebijakan kelulusan", "status": "not_configured"})
    else:
        checks.append({"key": "policy", "label": "Kebijakan kelulusan", "status": "passed"})
        if total_completed < policy.minimum_total_credit_units:
            blockers.append(f"SKS terverifikasi belum mencapai minimum {policy.minimum_total_credit_units}.")
        checks.append({
            "key": "minimum_total_credits", "label": "Minimum total SKS",
            "status": "passed" if total_completed >= policy.minimum_total_credit_units else "incomplete",
            "required": policy.minimum_total_credit_units, "completed": total_completed,
        })
        if elective_completed < policy.minimum_elective_credit_units:
            blockers.append(f"SKS pilihan belum mencapai minimum {policy.minimum_elective_credit_units}.")
        checks.append({
            "key": "minimum_elective_credits", "label": "Minimum SKS pilihan",
            "status": "passed" if elective_completed >= policy.minimum_elective_credit_units else "incomplete",
            "required": policy.minimum_elective_credit_units, "completed": elective_completed,
        })
        if policy.require_all_required_courses and courses_missing:
            blockers.append("Masih ada mata kuliah wajib yang belum memiliki bukti penyelesaian terverifikasi.")
        checks.append({
            "key": "required_courses", "label": "Seluruh mata kuliah wajib",
            "status": "passed" if not policy.require_all_required_courses or not courses_missing else "incomplete",
            "missing_count": len(courses_missing),
        })

    requirements = list(AcademicGraduationRequirement.objects.active().filter(
        organization=organization, cohort=cohort, is_active=True, is_mandatory=True,
    ))
    evidence_records = AcademicGraduationRequirementEvidence.objects.filter(
        organization=organization, membership=membership,
        requirement__in=requirements, deleted_at__isnull=True,
    ).order_by("requirement_id", "-version")
    latest_evidence = {}
    for evidence in evidence_records:
        latest_evidence.setdefault(evidence.requirement_id, evidence)

    missing_requirements = []
    for requirement in requirements:
        evidence = latest_evidence.get(requirement.pk)
        status = evidence.status if evidence else "missing"
        if status != AcademicGraduationRequirementEvidence.Status.VERIFIED:
            missing_requirements.append({
                "key": requirement.key,
                "label": requirement.label,
                "requirement_type": requirement.requirement_type,
                "status": status,
            })
            blockers.append(f"Persyaratan institusi belum diverifikasi: {requirement.label}.")
        checks.append({
            "key": f"institutional_{requirement.key}",
            "label": requirement.label,
            "status": "passed" if status == AcademicGraduationRequirementEvidence.Status.VERIFIED else (
                "incomplete" if status in ("missing", "rejected") else "pending"
            ),
            "evidence_status": status,
            "mandatory": True,
        })

    return {
        "cohort": {
            "id": str(cohort.pk), "code": cohort.code,
            "admission_year": cohort.admission_year,
            "program_name": cohort.program.name,
            "curriculum_title": cohort.curriculum_version.title,
        },
        "summary": {
            "completed_credit_units": total_completed,
            "elective_completed_credit_units": elective_completed,
            "required_courses_completed": len(completed_required),
            "required_courses_total": len(required),
            "missing_required_courses": len(courses_missing),
            "policy_configured": policy is not None,
            "mandatory_institutional_requirements": len(requirements),
            "institutional_requirements_verified": len(requirements) - len(missing_requirements),
        },
        "policy": None if policy is None else {
            "minimum_total_credit_units": policy.minimum_total_credit_units,
            "minimum_elective_credit_units": policy.minimum_elective_credit_units,
            "require_all_required_courses": policy.require_all_required_courses,
        },
        "checks": checks,
        "missing_required_courses": courses_missing,
        "missing_institutional_requirements": missing_requirements,
        "blockers": blockers,
        "status": "ready_for_institutional_review" if policy and not blockers else (
            "policy_not_configured" if policy is None else "not_ready"
        ),
        "limitations": [
            "IPK belum dinilai sebagai syarat kelulusan karena kebijakan ambang IPK belum dikonfigurasi.",
            "Masa studi minimum/maksimum belum dihitung otomatis; institusi dapat sementara menetapkannya sebagai persyaratan bukti manual.",
            "Bukti persyaratan institusi hanya berupa referensi privat; integrasi otomatis ke sistem keuangan, perpustakaan, laboratorium, dan repositori tugas akhir belum tersedia.",
            "Status ini adalah kesiapan untuk peninjauan institusi, bukan keputusan yudisium atau kelulusan resmi.",
        ],
        "source": "verified_academic_course_completions_cohort_policy_and_institutional_evidence",
    }
