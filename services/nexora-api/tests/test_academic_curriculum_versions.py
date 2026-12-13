import pytest
from rest_framework.test import APIClient

from apps.academic.models import AcademicCourse, AcademicCurriculumCourse, AcademicCurriculumVersion, AcademicProgram
from apps.control_plane.audit import ControlPlaneAuditEvent
from apps.identity.models import NexoraUser
from apps.organizations.services import OrganizationService


@pytest.fixture
def curriculum_version_context(db):
    owner = NexoraUser.objects.create(email="curriculum-version-owner@school.test", status=NexoraUser.Status.ACTIVE)
    organization = OrganizationService.create_organization(name="Versioned Curriculum School", created_by=owner)
    program = AcademicProgram.objects.create(organization=organization, code="CS", name="Computer Science")
    course = AcademicCourse.objects.create(
        organization=organization, code="CS101", name="Programming Fundamentals", credit_units=4,
    )
    client = APIClient()
    client.force_authenticate(user=owner)
    root = f"/api/v1/organizations/{organization.id}/academic"
    return {"owner": owner, "organization": organization, "program": program, "course": course, "client": client, "root": root}


@pytest.mark.django_db
def test_curriculum_version_draft_course_addition_publish_and_retire(curriculum_version_context):
    context = curriculum_version_context
    created = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(context["program"].id), "code": "2027", "title": "Curriculum 2027", "effective_from": "2027-01-01"},
        format="json",
    )
    assert created.status_code == 201
    version_id = created.data["data"]["id"]
    assert created.data["data"]["status"] == AcademicCurriculumVersion.Status.DRAFT

    added = context["client"].post(
        f'{context["root"]}/curriculum-versions/{version_id}/courses/',
        {"course_id": str(context["course"].id), "recommended_term": 1, "credit_units": 3, "requirement": "required"},
        format="json",
    )
    assert added.status_code == 201
    assert added.data["data"]["credit_units"] == 3

    published = context["client"].post(f'{context["root"]}/curriculum-versions/{version_id}/publish/', {}, format="json")
    assert published.status_code == 200
    assert published.data["data"]["status"] == AcademicCurriculumVersion.Status.PUBLISHED
    version = AcademicCurriculumVersion.objects.get(pk=version_id)
    assert version.published_by_id == context["owner"].id
    assert version.published_at is not None

    rejected_add = context["client"].post(
        f'{context["root"]}/curriculum-versions/{version_id}/courses/',
        {"course_id": str(context["course"].id), "recommended_term": 2, "credit_units": 3},
        format="json",
    )
    assert rejected_add.status_code == 400

    retired = context["client"].post(f'{context["root"]}/curriculum-versions/{version_id}/retire/', {}, format="json")
    assert retired.status_code == 200
    version.refresh_from_db()
    assert version.status == AcademicCurriculumVersion.Status.RETIRED
    assert version.retired_at is not None

    assert ControlPlaneAuditEvent.objects.filter(
        event_type="ACADEMIC_RESOURCE_CHANGED",
        metadata__resource_id=str(version_id),
        metadata__action="curriculum_version_published",
    ).exists()


@pytest.mark.django_db
def test_curriculum_version_cannot_publish_without_courses(curriculum_version_context):
    context = curriculum_version_context
    created = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(context["program"].id), "code": "2028", "title": "Curriculum 2028"},
        format="json",
    )
    version_id = created.data["data"]["id"]
    response = context["client"].post(f'{context["root"]}/curriculum-versions/{version_id}/publish/', {}, format="json")
    assert response.status_code == 400
    assert "courses" in str(response.data).lower()


@pytest.mark.django_db
def test_curriculum_version_api_rejects_cross_organization_program(curriculum_version_context):
    context = curriculum_version_context
    other_owner = NexoraUser.objects.create(email="curriculum-version-other@school.test", status=NexoraUser.Status.ACTIVE)
    other = OrganizationService.create_organization(name="Other Version School", created_by=other_owner)
    foreign_program = AcademicProgram.objects.create(organization=other, code="LAW", name="Law")
    response = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(foreign_program.id), "code": "2027", "title": "Foreign curriculum"},
        format="json",
    )
    assert response.status_code == 404
    assert not AcademicCurriculumVersion.objects.filter(organization=context["organization"]).exists()


@pytest.mark.django_db
def test_published_curriculum_version_model_rejects_metadata_mutation(curriculum_version_context):
    context = curriculum_version_context
    version = AcademicCurriculumVersion.objects.create(
        organization=context["organization"], program=context["program"], code="2029",
        title="Curriculum 2029", created_by=context["owner"],
    )
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    from django.utils import timezone
    version.published_at = timezone.now()
    version.published_by = context["owner"]
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    version.title = "Changed after publication"
    with pytest.raises(Exception, match="immutable"):
        version.save()

@pytest.mark.django_db
def test_published_curriculum_course_mapping_is_immutable(curriculum_version_context):
    context = curriculum_version_context
    version = AcademicCurriculumVersion.objects.create(
        organization=context["organization"], program=context["program"],
        code="2030", title="Curriculum 2030", created_by=context["owner"],
    )
    entry = AcademicCurriculumCourse.objects.create(
        organization=context["organization"], program=context["program"],
        course=context["course"], curriculum_version=version.code,
        recommended_term=1, credit_units=3,
    )
    from django.utils import timezone
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = context["owner"]
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    entry.credit_units = 4
    with pytest.raises(Exception, match="published or retired"):
        entry.full_clean()

@pytest.mark.django_db
def test_removed_draft_course_can_be_added_again(curriculum_version_context):
    context = curriculum_version_context
    created = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(context["program"].id), "code": "2031", "title": "Curriculum 2031"},
        format="json",
    )
    version_id = created.data["data"]["id"]
    path = f'{context["root"]}/curriculum-versions/{version_id}/courses/'
    body = {"course_id": str(context["course"].id), "recommended_term": 1, "credit_units": 3}
    first = context["client"].post(path, body, format="json")
    assert first.status_code == 201
    removed = context["client"].delete(f'{path}{first.data["data"]["id"]}/')
    assert removed.status_code == 200
    second = context["client"].post(path, body, format="json")
    assert second.status_code == 201


@pytest.mark.django_db
def test_curriculum_validation_reports_credit_totals_and_semester_distribution(curriculum_version_context):
    context = curriculum_version_context
    created = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(context["program"].id), "code": "2032", "title": "Curriculum 2032"},
        format="json",
    )
    version_id = created.data["data"]["id"]
    course_two = AcademicCourse.objects.create(
        organization=context["organization"], code="CS102", name="Data Structures", credit_units=4,
    )
    path = f'{context["root"]}/curriculum-versions/{version_id}/courses/'
    context["client"].post(
        path,
        {"course_id": str(context["course"].id), "recommended_term": 1, "credit_units": 3, "requirement": "required"},
        format="json",
    )
    context["client"].post(
        path,
        {"course_id": str(course_two.id), "recommended_term": 3, "credit_units": 2, "requirement": "elective"},
        format="json",
    )

    response = context["client"].get(f'{context["root"]}/curriculum-versions/{version_id}/validation/')

    assert response.status_code == 200
    report = response.data["data"]
    assert report["is_publishable"] is True
    assert report["summary"] == {
        "course_count": 2,
        "total_credit_units": 5,
        "required_course_count": 1,
        "required_credit_units": 3,
        "elective_course_count": 1,
        "elective_credit_units": 2,
        "semester_count": 2,
    }
    assert [item["term"] for item in report["semester_distribution"]] == [1, 3]
    assert any(item["code"] == "SEMESTER_GAPS" and item["semesters"] == [2] for item in report["warnings"])
    assert any(item["code"] == "EFFECTIVE_START_MISSING" for item in report["warnings"])


@pytest.mark.django_db
def test_curriculum_validation_blocks_empty_draft_publication(curriculum_version_context):
    context = curriculum_version_context
    created = context["client"].post(
        f'{context["root"]}/curriculum-versions/',
        {"program_id": str(context["program"].id), "code": "2033", "title": "Empty curriculum"},
        format="json",
    )
    version_id = created.data["data"]["id"]

    report_response = context["client"].get(f'{context["root"]}/curriculum-versions/{version_id}/validation/')
    publish_response = context["client"].post(
        f'{context["root"]}/curriculum-versions/{version_id}/publish/', {}, format="json",
    )

    assert report_response.status_code == 200
    assert report_response.data["data"]["is_publishable"] is False
    assert report_response.data["data"]["errors"][0]["code"] == "CURRICULUM_EMPTY"
    assert publish_response.status_code == 400
