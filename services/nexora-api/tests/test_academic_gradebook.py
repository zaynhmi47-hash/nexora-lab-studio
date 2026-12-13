from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.academic.gradebook_services import AcademicGradebookService
from apps.academic.issued_document_services import (
    canonical_document_hash, issue_official_document, issue_official_transcript, render_official_transcript_pdf,
    revoke_official_document, verify_official_document,
)
from apps.academic.models import (
    AcademicAssessmentComponent,
    AcademicClassroom,
    AcademicCourse,
    AcademicCourseCompletion,
    AcademicCourseOffering,
    AcademicEnrollment,
    AcademicFinalGrade,
    AcademicIssuedDocument,
    AcademicProgram,
    AcademicTerm,
)
from apps.access.models import Role
from apps.identity.models import NexoraUser
from apps.organizations.models import Membership
from apps.organizations.services import OrganizationService
from apps.academic.graduation_decision_services import record_graduation_decision


@pytest.fixture
def gradebook_context():
    instructor = NexoraUser.objects.create(
        email="gradebook-instructor@school.test", status=NexoraUser.Status.ACTIVE,
    )
    student = NexoraUser.objects.create(
        email="gradebook-student@school.test", status=NexoraUser.Status.ACTIVE,
    )
    organization = OrganizationService.create_organization(
        name="Gradebook School", created_by=instructor,
    )
    instructor_membership = Membership.objects.get(organization=organization, user=instructor)
    member_role = Role.objects.get(organization=organization, slug="member")
    student_membership = Membership.objects.create(
        organization=organization, user=student, role=member_role, status=Membership.Status.ACTIVE,
    )
    program = AcademicProgram.objects.create(
        organization=organization, code="GB", name="Gradebook Program",
    )
    term = AcademicTerm.objects.create(
        organization=organization, code="GB-2026", name="Gradebook Term",
        starts_on="2026-01-01", ends_on="2026-12-31", status=AcademicTerm.Status.ACTIVE,
    )
    classroom = AcademicClassroom.objects.create(
        organization=organization, program=program, term=term,
        code="GB-A", name="Gradebook Class", status=AcademicClassroom.Status.OPEN,
    )
    course = AcademicCourse.objects.create(
        organization=organization, code="GB101", name="Gradebook Basics", credit_units=3,
    )
    offering = AcademicCourseOffering.objects.create(
        organization=organization, classroom=classroom, course=course,
        code="GB101-A", status=AcademicCourseOffering.Status.OPEN,
    )
    AcademicEnrollment.objects.create(
        organization=organization, classroom=classroom, term=term,
        membership=instructor_membership, role=AcademicEnrollment.Role.INSTRUCTOR,
        status=AcademicEnrollment.Status.ACTIVE,
    )
    AcademicEnrollment.objects.create(
        organization=organization, classroom=classroom, term=term,
        membership=student_membership, role=AcademicEnrollment.Role.STUDENT,
        status=AcademicEnrollment.Status.ACTIVE,
    )
    return {
        "instructor": instructor, "student": student, "organization": organization,
        "student_membership": student_membership, "offering": offering, "course": course,
    }


@pytest.mark.django_db
def test_final_grade_uses_weighted_components_and_verifies_prerequisite_evidence(gradebook_context):
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("70"),
    )
    exam = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Exam", weight_percent=Decimal("60"),
    )
    project = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Project", weight_percent=Decimal("40"),
    )
    for component, score in ((exam, "80"), (project, "90")):
        entry = AcademicGradebookService.record_grade(
            organization=org, offering=offering, component=component,
            membership=ctx["student_membership"], score=Decimal(score),
            graded_by=ctx["instructor"],
        )
        AcademicGradebookService.publish_component_grade(entry=entry, published_by=ctx["instructor"])

    grade = AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )

    assert grade.final_score == Decimal("84.00")
    assert grade.outcome == AcademicFinalGrade.Outcome.PASSED
    completion = AcademicCourseCompletion.objects.get(
        organization=org, membership=ctx["student_membership"], course=ctx["course"],
    )
    assert completion.status == AcademicCourseCompletion.Status.VERIFIED
    assert completion.verified_by == ctx["instructor"]


@pytest.mark.django_db
def test_final_grade_requires_exactly_one_hundred_percent_weights(gradebook_context):
    ctx = gradebook_context
    AcademicGradebookService.configure_policy(
        organization=ctx["organization"], offering=ctx["offering"],
        passing_score=Decimal("60"),
    )
    AcademicGradebookService.create_component(
        organization=ctx["organization"], offering=ctx["offering"],
        name="Exam", weight_percent=Decimal("80"),
    )
    with pytest.raises(ValidationError, match="100 percent"):
        AcademicGradebookService.calculate_final_score(
            organization=ctx["organization"], offering=ctx["offering"],
            membership=ctx["student_membership"],
        )


@pytest.mark.django_db
def test_grade_entry_requires_classroom_assigned_instructor(gradebook_context):
    ctx = gradebook_context
    outsider = NexoraUser.objects.create(
        email="gradebook-outsider@school.test", status=NexoraUser.Status.ACTIVE,
    )
    member_role = Role.objects.get(organization=ctx["organization"], slug="member")
    Membership.objects.create(
        organization=ctx["organization"], user=outsider, role=member_role, status=Membership.Status.ACTIVE,
    )
    component = AcademicGradebookService.create_component(
        organization=ctx["organization"], offering=ctx["offering"],
        name="Quiz", weight_percent=Decimal("100"),
    )
    with pytest.raises(ValidationError, match="assigned"):
        AcademicGradebookService.record_grade(
            organization=ctx["organization"], offering=ctx["offering"],
            component=component, membership=ctx["student_membership"],
            score=Decimal("90"), graded_by=outsider,
        )


@pytest.mark.django_db
def test_revision_reconciles_only_its_own_prerequisite_evidence(gradebook_context):
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("70"),
    )
    component = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Final Exam",
        weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=org, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("85"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(
        entry=entry, published_by=ctx["instructor"],
    )
    grade = AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )
    evidence = AcademicCourseCompletion.objects.get(
        organization=org, membership=ctx["student_membership"],
        course=ctx["course"], evidence_reference=f"gradebook:final-grade:{grade.pk}",
    )

    revised = AcademicGradebookService.revise_final_grade(
        grade=grade, new_score=Decimal("50"), changed_by=ctx["instructor"],
        reason="Correction after assessment moderation",
    )

    evidence.refresh_from_db()
    assert revised.outcome == AcademicFinalGrade.Outcome.FAILED
    assert evidence.status == AcademicCourseCompletion.Status.REJECTED
    assert evidence.verified_at is None
    assert evidence.verified_by is None

@pytest.mark.django_db
def test_student_progress_counts_only_verified_curriculum_completions(gradebook_context):
    from django.utils import timezone
    from apps.academic.models import AcademicCohort, AcademicCourseCompletion, AcademicCurriculumCourse, AcademicCurriculumVersion
    from apps.academic.progress_services import build_student_progress
    ctx = gradebook_context
    org, member, course = ctx["organization"], ctx["student_membership"], ctx["course"]
    program = ctx["offering"].classroom.program
    version = AcademicCurriculumVersion.objects.create(organization=org, program=program, code="PROGRESS-2026", title="Progress Curriculum", created_by=ctx["instructor"])
    AcademicCurriculumCourse.objects.create(organization=org, program=program, course=course, curriculum_version=version.code, recommended_term=1, credit_units=3, requirement=AcademicCurriculumCourse.Requirement.REQUIRED)
    elective = type(course).objects.create(organization=org, code="GB102", name="Elective Course", credit_units=2)
    AcademicCurriculumCourse.objects.create(organization=org, program=program, course=elective, curriculum_version=version.code, recommended_term=2, credit_units=2, requirement=AcademicCurriculumCourse.Requirement.ELECTIVE)
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = ctx["instructor"]
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    cohort = AcademicCohort.objects.create(organization=org, program=program, curriculum_version=version, code="PROGRESS-2026", admission_year=2026)
    classroom = ctx["offering"].classroom
    classroom.cohort = cohort
    classroom.save(update_fields=("cohort", "updated_at"))
    AcademicCourseCompletion.objects.create(organization=org, membership=member, course=course, status=AcademicCourseCompletion.Status.PENDING)
    result = build_student_progress(organization=org, membership=member)
    assert result["summary"]["completed_credit_units"] == 0
    AcademicCourseCompletion.objects.create(organization=org, membership=member, course=course, status=AcademicCourseCompletion.Status.VERIFIED, completed_at=timezone.now(), verified_at=timezone.now(), verified_by=ctx["instructor"])
    result = build_student_progress(organization=org, membership=member)
    assert result["summary"]["completed_credit_units"] == 3
    assert result["summary"]["remaining_credit_units"] == 2
    assert result["summary"]["completion_percent"] == 60.0
    assert [item["status"] for item in result["courses"]] == ["completed", "not_completed"]


@pytest.mark.django_db
def test_student_transcript_lists_published_attempts_and_grade_revisions(gradebook_context):
    ctx = gradebook_context
    organization, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=organization, offering=offering,
        max_score=Decimal("100"), passing_score=Decimal("70"),
    )
    component = AcademicGradebookService.create_component(
        organization=organization, offering=offering,
        name="Final Exam", weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=organization, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("82"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(
        entry=entry, published_by=ctx["instructor"],
    )
    grade = AcademicGradebookService.publish_final_grade(
        organization=organization, offering=offering,
        membership=ctx["student_membership"], published_by=ctx["instructor"],
    )
    AcademicGradebookService.revise_final_grade(
        grade=grade, new_score=Decimal("88"), changed_by=ctx["instructor"],
        reason="Nilai hasil moderasi",
    )

    from apps.academic.transcript_services import build_student_transcript
    result = build_student_transcript(
        organization=organization, membership=ctx["student_membership"],
    )

    assert result["summary"] == {"record_count": 1, "passed_count": 1, "failed_count": 0}
    assert result["records"][0]["course_code"] == "GB101"
    assert result["records"][0]["credit_units"] == 3
    assert result["records"][0]["attempt_number"] == 1
    assert result["records"][0]["final_score"] == "88.00"
    assert result["records"][0]["revisions"][0]["previous_score"] == "82.00"
    assert result["records"][0]["revisions"][0]["new_score"] == "88.00"
    assert result["gpa_available"] is False


@pytest.mark.django_db
def test_graduation_readiness_requires_cohort_policy_and_verified_academic_evidence(gradebook_context):
    from django.utils import timezone
    from apps.academic.models import (
        AcademicCohort, AcademicCourseCompletion, AcademicCurriculumCourse,
        AcademicCurriculumVersion, AcademicGraduationPolicy,
    )
    from apps.academic.graduation_services import build_student_graduation_readiness

    ctx = gradebook_context
    org, member, course = ctx["organization"], ctx["student_membership"], ctx["course"]
    program = ctx["offering"].classroom.program
    version = AcademicCurriculumVersion.objects.create(
        organization=org, program=program, code="GRAD-2026",
        title="Graduation Curriculum", created_by=ctx["instructor"],
    )
    AcademicCurriculumCourse.objects.create(
        organization=org, program=program, course=course,
        curriculum_version=version.code, recommended_term=1, credit_units=3,
        requirement=AcademicCurriculumCourse.Requirement.REQUIRED,
    )
    elective = AcademicCourse.objects.create(
        organization=org, code="GB103", name="Graduation Elective", credit_units=2,
    )
    AcademicCurriculumCourse.objects.create(
        organization=org, program=program, course=elective,
        curriculum_version=version.code, recommended_term=2, credit_units=2,
        requirement=AcademicCurriculumCourse.Requirement.ELECTIVE,
    )
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = ctx["instructor"]
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    cohort = AcademicCohort.objects.create(
        organization=org, program=program, curriculum_version=version,
        code="GRAD-2026", admission_year=2026,
    )
    classroom = ctx["offering"].classroom
    classroom.cohort = cohort
    classroom.save(update_fields=("cohort", "updated_at"))

    result = build_student_graduation_readiness(organization=org, membership=member)
    assert result["status"] == "policy_not_configured"

    AcademicGraduationPolicy.objects.create(
        organization=org, cohort=cohort,
        minimum_total_credit_units=3, minimum_elective_credit_units=0,
    )
    AcademicCourseCompletion.objects.create(
        organization=org, membership=member, course=course,
        status=AcademicCourseCompletion.Status.PENDING,
    )
    result = build_student_graduation_readiness(organization=org, membership=member)
    assert result["status"] == "not_ready"
    assert result["summary"]["completed_credit_units"] == 0
    assert result["missing_required_courses"][0]["course_code"] == course.code

    AcademicCourseCompletion.objects.create(
        organization=org, membership=member, course=course,
        status=AcademicCourseCompletion.Status.VERIFIED,
        completed_at=timezone.now(), verified_at=timezone.now(),
        verified_by=ctx["instructor"],
    )
    result = build_student_graduation_readiness(organization=org, membership=member)
    assert result["status"] == "ready_for_institutional_review"
    assert result["summary"]["completed_credit_units"] == 3
    assert result["checks"][1]["status"] == "passed"


@pytest.mark.django_db
def test_configured_grade_scale_calculates_credit_weighted_gpa(gradebook_context):
    from apps.academic.grade_scale_services import calculate_student_gpa, configure_grade_scale
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("60"),
    )
    component = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Final Exam",
        weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=org, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("88"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(entry=entry, published_by=ctx["instructor"])
    AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )
    scale = configure_grade_scale(
        organization=org, program=offering.classroom.program,
        title="Skala Akademik 4.00", minimum_score=Decimal("0"),
        maximum_score=Decimal("100"), repeat_attempt_policy="latest",
        bands=[
            {"minimum_score": Decimal("0"), "maximum_score": Decimal("59.99"), "grade_letter": "E", "grade_point": Decimal("0.00"), "is_passing": False},
            {"minimum_score": Decimal("60"), "maximum_score": Decimal("69.99"), "grade_letter": "D", "grade_point": Decimal("1.00")},
            {"minimum_score": Decimal("70"), "maximum_score": Decimal("79.99"), "grade_letter": "C", "grade_point": Decimal("2.00")},
            {"minimum_score": Decimal("80"), "maximum_score": Decimal("89.99"), "grade_letter": "B", "grade_point": Decimal("3.00")},
            {"minimum_score": Decimal("90"), "maximum_score": Decimal("100"), "grade_letter": "A", "grade_point": Decimal("4.00")},
        ],
    )
    result = calculate_student_gpa(
        organization=org, membership=ctx["student_membership"],
        program=offering.classroom.program,
    )
    assert scale.version == 1
    assert result["available"] is True
    assert result["value"] == "3.00"
    assert result["credit_units"] == 3
    assert result["repeat_attempt_policy"] == "latest"
    semester_result = calculate_student_gpa(
        organization=org, membership=ctx["student_membership"],
        program=offering.classroom.program, term=offering.classroom.term,
    )
    assert semester_result["available"] is True
    assert semester_result["value"] == "3.00"
    assert semester_result["credit_units"] == 3
    assert semester_result["period"]["term_code"] == offering.classroom.term.code
    from apps.academic.transcript_services import build_student_transcript
    transcript = build_student_transcript(organization=org, membership=ctx["student_membership"])
    assert len(transcript["semester_results"]) == 1
    assert transcript["semester_results"][0]["value"] == "3.00"


@pytest.mark.django_db
def test_grade_scale_rejects_overlapping_or_gapped_bands(gradebook_context):
    from apps.academic.grade_scale_services import configure_grade_scale
    ctx = gradebook_context
    common = {
        "organization": ctx["organization"],
        "program": ctx["offering"].classroom.program,
        "title": "Invalid scale",
        "minimum_score": Decimal("0"),
        "maximum_score": Decimal("100"),
        "repeat_attempt_policy": "latest",
    }
    with pytest.raises(ValidationError, match="overlap"):
        configure_grade_scale(**common, bands=[
            {"minimum_score": Decimal("0"), "maximum_score": Decimal("60"), "grade_letter": "D", "grade_point": Decimal("1")},
            {"minimum_score": Decimal("60"), "maximum_score": Decimal("100"), "grade_letter": "A", "grade_point": Decimal("4")},
        ])
    with pytest.raises(ValidationError, match="contiguous"):
        configure_grade_scale(**common, bands=[
            {"minimum_score": Decimal("0"), "maximum_score": Decimal("49.99"), "grade_letter": "E", "grade_point": Decimal("0")},
            {"minimum_score": Decimal("50.01"), "maximum_score": Decimal("100"), "grade_letter": "A", "grade_point": Decimal("4")},
        ])



@pytest.mark.django_db
def test_official_transcript_issue_and_public_verification_are_private_and_immutable(gradebook_context):
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("60"),
    )
    component = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Final Exam",
        weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=org, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("85"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(entry=entry, published_by=ctx["instructor"])
    AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )

    document = issue_official_transcript(
        organization=org, membership=ctx["student_membership"],
        issued_by=ctx["instructor"],
    )
    assert document.status == AcademicIssuedDocument.Status.ISSUED
    assert document.document_snapshot["transcript"]["records"]
    assert document.content_hash == canonical_document_hash(document.document_snapshot)

    public_result = verify_official_document(token=document.public_token)
    assert public_result["valid"] is True
    assert public_result["integrity"] == "intact"
    assert public_result["serial_number"] == document.serial_number
    assert "student" not in public_result
    assert "transcript" not in public_result
    assert "content_hash" not in public_result
    pdf = render_official_transcript_pdf(document=document, verification_url="https://dignity.test/verify/token/")
    assert pdf.read(4) == b"%PDF"

    with pytest.raises(RuntimeError, match="immutable"):
        document.document_snapshot = {"tampered": True}
        document.save()


@pytest.mark.django_db
def test_public_verification_detects_snapshot_tampering(gradebook_context):
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("60"),
    )
    component = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Final Exam",
        weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=org, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("85"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(entry=entry, published_by=ctx["instructor"])
    AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )
    document = issue_official_transcript(
        organization=org, membership=ctx["student_membership"],
        issued_by=ctx["instructor"],
    )
    AcademicIssuedDocument.objects.filter(pk=document.pk).update(
        document_snapshot={"tampered": True},
    )
    result = verify_official_document(token=document.public_token)
    assert result["valid"] is False
    assert result["integrity"] == "failed"



@pytest.mark.django_db
def test_revoked_official_transcript_is_no_longer_valid(gradebook_context):
    ctx = gradebook_context
    org, offering = ctx["organization"], ctx["offering"]
    AcademicGradebookService.configure_policy(
        organization=org, offering=offering, max_score=Decimal("100"),
        passing_score=Decimal("60"),
    )
    component = AcademicGradebookService.create_component(
        organization=org, offering=offering, name="Final Exam",
        weight_percent=Decimal("100"),
    )
    entry = AcademicGradebookService.record_grade(
        organization=org, offering=offering, component=component,
        membership=ctx["student_membership"], score=Decimal("85"),
        graded_by=ctx["instructor"],
    )
    AcademicGradebookService.publish_component_grade(entry=entry, published_by=ctx["instructor"])
    AcademicGradebookService.publish_final_grade(
        organization=org, offering=offering, membership=ctx["student_membership"],
        published_by=ctx["instructor"],
    )
    document = issue_official_transcript(
        organization=org, membership=ctx["student_membership"],
        issued_by=ctx["instructor"],
    )
    revoke_official_document(
        document=document, revoked_by=ctx["instructor"], reason="Correction required.",
    )
    result = verify_official_document(token=document.public_token)
    assert result["valid"] is False
    assert result["status"] == AcademicIssuedDocument.Status.REVOKED


@pytest.mark.django_db
def test_institutional_graduation_decision_gates_certificate_and_status_letter(gradebook_context):
    from django.utils import timezone
    from apps.academic.models import (
        AcademicCohort, AcademicCourseCompletion, AcademicCurriculumCourse,
        AcademicCurriculumVersion, AcademicGraduationDecision, AcademicGraduationPolicy,
        AcademicYudisiumCommitteeMember,
    )

    ctx = gradebook_context
    org, member, course = ctx["organization"], ctx["student_membership"], ctx["course"]
    instructor, program = ctx["instructor"], ctx["offering"].classroom.program
    version = AcademicCurriculumVersion.objects.create(
        organization=org, program=program, code="DECISION-2026",
        title="Decision Curriculum", created_by=instructor,
    )
    AcademicCurriculumCourse.objects.create(
        organization=org, program=program, course=course,
        curriculum_version=version.code, recommended_term=1, credit_units=3,
        requirement=AcademicCurriculumCourse.Requirement.REQUIRED,
    )
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = instructor
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    cohort = AcademicCohort.objects.create(
        organization=org, program=program, curriculum_version=version,
        code="DECISION-2026", admission_year=2026,
    )
    classroom = ctx["offering"].classroom
    classroom.cohort = cohort
    classroom.save(update_fields=("cohort", "updated_at"))
    AcademicGraduationPolicy.objects.create(
        organization=org, cohort=cohort, minimum_total_credit_units=3,
        minimum_elective_credit_units=0, require_all_required_courses=True,
    )
    from apps.academic.yudisium_services import (
        add_yudisium_committee_member, create_yudisium_session,
        update_yudisium_attendance, update_yudisium_session,
    )
    session = create_yudisium_session(
        organization=org, cohort_id=cohort.pk, created_by=instructor,
        title="Sidang Yudisium 2026", scheduled_at=timezone.now(), quorum_required=1,
    )
    instructor_membership = Membership.objects.get(organization=org, user=instructor)
    chair = add_yudisium_committee_member(
        session=session, membership_id=instructor_membership.pk,
        role=AcademicYudisiumCommitteeMember.Role.CHAIR, added_by=instructor,
    )
    update_yudisium_attendance(
        session=session, committee_member_id=chair.pk,
        attendance=AcademicYudisiumCommitteeMember.Attendance.PRESENT,
        note="", updated_by=instructor,
    )
    session = update_yudisium_session(
        session=session, actor=instructor,
        payload={"status": "completed", "minutes": "Berita acara sidang yudisium."},
    )

    with pytest.raises(ValidationError, match="belum memenuhi"):
        record_graduation_decision(
            organization=org, membership=member, decided_by=instructor,
            decision=AcademicGraduationDecision.Decision.APPROVED,
            reference_number="YUD/001/2026", reason="Initial review.",
            yudisium_session=session,
        )

    AcademicCourseCompletion.objects.create(
        organization=org, membership=member, course=course,
        status=AcademicCourseCompletion.Status.VERIFIED,
        completed_at=timezone.now(), verified_at=timezone.now(), verified_by=instructor,
    )
    approved = record_graduation_decision(
        organization=org, membership=member, decided_by=instructor,
        decision=AcademicGraduationDecision.Decision.APPROVED,
        reference_number="YUD/001/2026", reason="All configured academic checks passed.",
        yudisium_session=session,
    )
    assert approved.version == 1
    assert approved.readiness_snapshot["status"] == "ready_for_institutional_review"

    certificate = issue_official_document(
        organization=org, membership=member, issued_by=instructor,
        document_type=AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE,
    )
    assert certificate.document_type == AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE
    assert certificate.document_snapshot["graduation"]["decision_reference"] == "YUD/001/2026"
    assert certificate.document_snapshot["graduation"]["yudisium_session"]["id"] == str(session.pk)
    assert render_official_transcript_pdf(
        document=certificate, verification_url="https://dignity.test/verify/certificate/",
    ).read(4) == b"%PDF"

    status_letter = issue_official_document(
        organization=org, membership=member, issued_by=instructor,
        document_type=AcademicIssuedDocument.DocumentType.STUDENT_STATUS_LETTER,
    )
    assert status_letter.document_snapshot["enrollments"][0]["term_code"] == "GB-2026"
    assert render_official_transcript_pdf(
        document=status_letter, verification_url="https://dignity.test/verify/status/",
    ).read(4) == b"%PDF"

    rejected = record_graduation_decision(
        organization=org, membership=member, decided_by=instructor,
        decision=AcademicGraduationDecision.Decision.REJECTED,
        reference_number="YUD/002/2026", reason="Institutional hold pending final review.",
    )
    assert rejected.version == 2
    with pytest.raises(ValidationError, match="approved institutional graduation decision"):
        issue_official_document(
            organization=org, membership=member, issued_by=instructor,
            document_type=AcademicIssuedDocument.DocumentType.GRADUATION_CERTIFICATE,
        )


@pytest.mark.django_db
def test_mandatory_yudisium_evidence_blocks_readiness_until_latest_version_is_verified(gradebook_context):
    from django.utils import timezone
    from apps.academic.models import (
        AcademicCohort, AcademicCourseCompletion, AcademicCurriculumCourse,
        AcademicCurriculumVersion, AcademicGraduationPolicy,
        AcademicGraduationRequirement, AcademicGraduationRequirementEvidence,
    )
    from apps.academic.graduation_services import build_student_graduation_readiness

    ctx = gradebook_context
    org, member, course = ctx["organization"], ctx["student_membership"], ctx["course"]
    instructor, program = ctx["instructor"], ctx["offering"].classroom.program
    version = AcademicCurriculumVersion.objects.create(
        organization=org, program=program, code="YUD-2026",
        title="Yudisium Curriculum", created_by=instructor,
    )
    AcademicCurriculumCourse.objects.create(
        organization=org, program=program, course=course,
        curriculum_version=version.code, recommended_term=1, credit_units=3,
        requirement=AcademicCurriculumCourse.Requirement.REQUIRED,
    )
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = instructor
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    cohort = AcademicCohort.objects.create(
        organization=org, program=program, curriculum_version=version,
        code="YUD-2026", admission_year=2026,
    )
    classroom = ctx["offering"].classroom
    classroom.cohort = cohort
    classroom.save(update_fields=("cohort", "updated_at"))
    AcademicGraduationPolicy.objects.create(
        organization=org, cohort=cohort, minimum_total_credit_units=3,
        minimum_elective_credit_units=0, require_all_required_courses=True,
    )
    AcademicCourseCompletion.objects.create(
        organization=org, membership=member, course=course,
        status=AcademicCourseCompletion.Status.VERIFIED,
        completed_at=timezone.now(), verified_at=timezone.now(), verified_by=instructor,
    )
    requirement = AcademicGraduationRequirement.objects.create(
        organization=org, cohort=cohort, key="thesis-defense",
        requirement_type=AcademicGraduationRequirement.RequirementType.THESIS,
        label="Sidang tugas akhir", is_mandatory=True,
    )
    submitted = AcademicGraduationRequirementEvidence.objects.create(
        organization=org, requirement=requirement, membership=member, version=1,
        status=AcademicGraduationRequirementEvidence.Status.PENDING,
        evidence_reference="private://thesis/submission-001",
        submission_note="Dokumen telah diserahkan.",
        submitted_by=instructor, submitted_at=timezone.now(),
    )

    readiness = build_student_graduation_readiness(organization=org, membership=member)
    assert readiness["status"] == "not_ready"
    assert readiness["missing_institutional_requirements"][0]["status"] == "pending"

    reviewed = AcademicGraduationRequirementEvidence.objects.create(
        organization=org, requirement=requirement, membership=member, version=2,
        status=AcademicGraduationRequirementEvidence.Status.VERIFIED,
        evidence_reference=submitted.evidence_reference,
        submission_note=submitted.submission_note,
        reviewer_note="Bukti sidang telah diverifikasi.",
        submitted_by=instructor, reviewed_by=instructor,
        submitted_at=submitted.submitted_at, reviewed_at=timezone.now(),
    )
    readiness = build_student_graduation_readiness(organization=org, membership=member)
    assert readiness["status"] == "ready_for_institutional_review"
    assert readiness["summary"]["mandatory_institutional_requirements"] == 1
    assert readiness["summary"]["institutional_requirements_verified"] == 1
    assert readiness["missing_institutional_requirements"] == []
    with pytest.raises(RuntimeError, match="immutable"):
        reviewed.status = AcademicGraduationRequirementEvidence.Status.REJECTED
        reviewed.save()
