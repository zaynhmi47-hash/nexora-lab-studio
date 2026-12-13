from collections import defaultdict

from django.core.exceptions import ValidationError

from apps.academic.grade_scale_services import calculate_student_gpa
from apps.academic.models import AcademicFinalGrade, AcademicProgram


def build_student_transcript(*, organization, membership):
    if membership.organization_id != organization.id or membership.status != "active":
        raise ValidationError({"membership": "Keanggotaan aktif pada institusi ini diperlukan."})

    grades = list(
        AcademicFinalGrade.objects.active().filter(
            organization=organization,
            membership=membership,
            status=AcademicFinalGrade.Status.PUBLISHED,
        ).select_related(
            "offering__course",
            "offering__classroom__term",
            "offering__classroom__program",
            "offering__curriculum_entry",
            "published_by",
        ).prefetch_related("revisions__changed_by").order_by(
            "offering__classroom__term__starts_on",
            "offering__classroom__term__code",
            "offering__course__code",
            "published_at",
        )
    )

    attempts = defaultdict(int)
    records = []
    passed_count = 0
    failed_count = 0
    program_ids = {grade.offering.classroom.program_id for grade in grades}
    for grade in grades:
        course = grade.offering.course
        term = grade.offering.classroom.term
        attempts[course.pk] += 1
        credit_units = (
            grade.offering.curriculum_entry.credit_units
            if grade.offering.curriculum_entry_id
            else course.credit_units
        )
        if grade.outcome == AcademicFinalGrade.Outcome.PASSED:
            passed_count += 1
        elif grade.outcome == AcademicFinalGrade.Outcome.FAILED:
            failed_count += 1
        revisions = [{
            "revision_number": revision.revision_number,
            "previous_score": str(revision.previous_score) if revision.previous_score is not None else None,
            "new_score": str(revision.new_score),
            "reason": revision.reason,
            "changed_by": revision.changed_by.email,
            "changed_at": revision.created_at.isoformat() if revision.created_at else None,
        } for revision in grade.revisions.all().order_by("revision_number")]
        records.append({
            "final_grade_id": str(grade.pk),
            "course_id": str(course.pk),
            "course_code": course.code,
            "course_name": course.name,
            "credit_units": credit_units,
            "term_code": term.code,
            "term_name": term.name,
            "term_starts_on": term.starts_on.isoformat(),
            "term_ends_on": term.ends_on.isoformat(),
            "attempt_number": attempts[course.pk],
            "final_score": str(grade.final_score) if grade.final_score is not None else None,
            "outcome": grade.outcome,
            "published_at": grade.published_at.isoformat() if grade.published_at else None,
            "published_by": grade.published_by.email if grade.published_by_id else None,
            "revisions": revisions,
        })

    if len(program_ids) == 1:
        program = AcademicProgram.objects.get(pk=next(iter(program_ids)), organization=organization)
        gpa = calculate_student_gpa(organization=organization, membership=membership, program=program)
    elif len(program_ids) > 1:
        gpa = {"available": False, "value": None, "credit_units": 0,
               "note": "IPK belum tersedia: transkrip mencakup lebih dari satu program studi."}
    else:
        gpa = {"available": False, "value": None, "credit_units": 0,
               "note": "IPK belum tersedia: belum ada nilai akhir yang dipublikasikan."}

    semester_results = []
    if len(program_ids) == 1:
        program = AcademicProgram.objects.get(pk=next(iter(program_ids)), organization=organization)
        periods = {}
        for grade in grades:
            term = grade.offering.classroom.term
            periods[term.pk] = term
        for term in sorted(periods.values(), key=lambda item: (item.starts_on, item.code), reverse=True):
            semester_results.append(calculate_student_gpa(
                organization=organization, membership=membership, program=program, term=term,
            ))

    return {
        "summary": {
            "record_count": len(records),
            "passed_count": passed_count,
            "failed_count": failed_count,
        },
        "records": records,
        "semester_results": semester_results,
        "source": "published_academic_final_grades",
        "gpa": gpa,
        "gpa_available": gpa["available"],
        "gpa_note": gpa["note"],
    }
