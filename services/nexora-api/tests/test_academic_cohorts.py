from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.academic.models import AcademicCohort, AcademicCurriculumVersion, AcademicProgram
from apps.identity.models import NexoraUser
from apps.organizations.services import OrganizationService


@pytest.fixture
def cohort_context(db):
    owner = NexoraUser.objects.create(email="cohort-owner@school.test", status=NexoraUser.Status.ACTIVE)
    organization = OrganizationService.create_organization(name="Cohort School", created_by=owner)
    program = AcademicProgram.objects.create(organization=organization, code="IF", name="Informatika")
    client = APIClient()
    client.force_authenticate(user=owner)
    root = f"/api/v1/organizations/{organization.id}/academic"
    version = AcademicCurriculumVersion.objects.create(
        organization=organization,
        program=program,
        code="CURR-2027",
        title="Kurikulum 2027",
        created_by=owner,
    )
    from django.utils import timezone
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = owner
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    return {
        "owner": owner,
        "organization": organization,
        "program": program,
        "version": version,
        "client": client,
        "root": root,
    }


@pytest.mark.django_db
def test_cohort_binds_program_admission_year_to_published_curriculum(cohort_context):
    context = cohort_context
    response = context["client"].post(
        f'{context["root"]}/cohorts/',
        {
            "program_id": str(context["program"].id),
            "curriculum_version_id": str(context["version"].id),
            "admission_year": 2027,
            "code": "IF-2027",
            "name": "Informatika Angkatan 2027",
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["data"]["admission_year"] == 2027
    assert response.data["data"]["curriculum_version_id"] == str(context["version"].id)
    cohort = AcademicCohort.objects.get(pk=response.data["data"]["id"])
    assert cohort.program_id == context["program"].id
    assert cohort.curriculum_version_id == context["version"].id


@pytest.mark.django_db
def test_cohort_rejects_draft_curriculum(cohort_context):
    context = cohort_context
    draft = AcademicCurriculumVersion.objects.create(
        organization=context["organization"],
        program=context["program"],
        code="DRAFT-2028",
        title="Draft 2028",
        created_by=context["owner"],
    )
    response = context["client"].post(
        f'{context["root"]}/cohorts/',
        {
            "program_id": str(context["program"].id),
            "curriculum_version_id": str(draft.id),
            "admission_year": 2028,
            "code": "IF-2028",
        },
        format="json",
    )
    assert response.status_code == 400
    assert not AcademicCohort.objects.filter(code="IF-2028").exists()


@pytest.mark.django_db
def test_cohort_rejects_duplicate_program_admission_year(cohort_context):
    context = cohort_context
    body = {
        "program_id": str(context["program"].id),
        "curriculum_version_id": str(context["version"].id),
        "admission_year": 2027,
        "code": "IF-2027",
    }
    first = context["client"].post(f'{context["root"]}/cohorts/', body, format="json")
    second = context["client"].post(
        f'{context["root"]}/cohorts/',
        {**body, "code": "IF-2027-ALT"},
        format="json",
    )
    assert first.status_code == 201
    assert second.status_code == 400
    assert AcademicCohort.objects.filter(program=context["program"], admission_year=2027).count() == 1


@pytest.mark.django_db
def test_cohort_api_does_not_expose_another_organization_curriculum(cohort_context):
    context = cohort_context
    other_owner = NexoraUser.objects.create(email="cohort-other@school.test", status=NexoraUser.Status.ACTIVE)
    other_org = OrganizationService.create_organization(name="Other Cohort School", created_by=other_owner)
    other_program = AcademicProgram.objects.create(organization=other_org, code="LAW", name="Hukum")
    other_version = AcademicCurriculumVersion.objects.create(
        organization=other_org, program=other_program, code="LAW-2027",
        title="Hukum 2027", created_by=other_owner,
    )
    response = context["client"].post(
        f'{context["root"]}/cohorts/',
        {
            "program_id": str(context["program"].id),
            "curriculum_version_id": str(other_version.id),
            "admission_year": 2027,
            "code": "FOREIGN-2027",
        },
        format="json",
    )
    assert response.status_code == 400
    assert not AcademicCohort.objects.filter(code="FOREIGN-2027").exists()


@pytest.mark.django_db
def test_cohort_rejects_curriculum_outside_admission_year(cohort_context):
    context = cohort_context
    context_version = context["version"]
    version = AcademicCurriculumVersion.objects.create(
        organization=context["organization"],
        program=context["program"],
        code="CURR-2028",
        title="Kurikulum 2028",
        effective_from=date(2028, 1, 1),
        created_by=context["owner"],
    )
    from django.utils import timezone
    version.status = AcademicCurriculumVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = context["owner"]
    version.save(update_fields=("status", "published_at", "published_by", "updated_at"))
    response = context["client"].post(
        f'{context["root"]}/cohorts/',
        {
            "program_id": str(context["program"].id),
            "curriculum_version_id": str(version.id),
            "admission_year": 2027,
            "code": "IF-2027-INVALID",
        },
        format="json",
    )
    assert response.status_code == 400
    assert not AcademicCohort.objects.filter(code="IF-2027-INVALID").exists()
