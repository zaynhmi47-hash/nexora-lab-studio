import pytest
from rest_framework.test import APIClient

from apps.career.models import CareerExperience, CareerProject
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_career_experience_api_is_owner_scoped_and_supports_create():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-owner@example.com")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-other@example.com")
    CareerExperience.objects.create(
        user=other,
        role_title="Private engineer",
        organization_name="Other Company",
        start_date="2024-01-01",
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get("/api/v1/career/experiences/")
    assert response.status_code == 200
    assert response.json() == []

    created = client.post("/api/v1/career/experiences/", {
        "role_title": "Software Developer",
        "organization_name": "Nexora",
        "employment_type": "full_time",
        "start_date": "2025-01-01",
        "is_current": True,
    }, format="json")
    assert created.status_code == 201
    assert created.json()["role_title"] == "Software Developer"
    assert CareerExperience.objects.filter(user=owner, role_title="Software Developer").exists()


@pytest.mark.django_db
def test_career_experience_rejects_invalid_date_range():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-date@example.com")
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post("/api/v1/career/experiences/", {
        "role_title": "Designer",
        "organization_name": "Studio",
        "start_date": "2025-06-01",
        "end_date": "2025-05-01",
    }, format="json")

    assert response.status_code == 400


@pytest.mark.django_db
def test_career_project_defaults_to_private_and_is_owner_scoped():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-project-owner@example.com")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-project-other@example.com")
    CareerProject.objects.create(
        user=other,
        title="Private project of another user",
        visibility=CareerProject.Visibility.PRIVATE,
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    created = client.post("/api/v1/career/projects/", {
        "title": "Personal portfolio",
        "summary": "A project built to practice product design.",
        "skills": ["Research", "Prototyping"],
    }, format="json")
    assert created.status_code == 201
    assert created.json()["visibility"] == "private"
    listed = client.get("/api/v1/career/projects/")
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()] == ["Personal portfolio"]


@pytest.mark.django_db
def test_career_project_rejects_invalid_skills_and_completed_without_date():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-project-validation@example.com")
    client = APIClient()
    client.force_authenticate(user=user)

    invalid_skills = client.post("/api/v1/career/projects/", {
        "title": "Invalid skills",
        "skills": ["Python", ""],
    }, format="json")
    assert invalid_skills.status_code == 400

    missing_date = client.post("/api/v1/career/projects/", {
        "title": "Finished project",
        "status": "completed",
    }, format="json")
    assert missing_date.status_code == 400


@pytest.mark.django_db
def test_career_endpoints_require_authentication():
    client = APIClient()
    assert client.get("/api/v1/career/experiences/").status_code == 401
    assert client.get("/api/v1/career/projects/").status_code == 401


@pytest.mark.django_db
def test_career_experience_update_and_delete_are_owner_scoped():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-crud-owner@example.com")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-crud-other@example.com")
    own = CareerExperience.objects.create(
        user=owner, role_title="Junior developer", organization_name="Studio",
        start_date="2024-01-01",
    )
    foreign = CareerExperience.objects.create(
        user=other, role_title="Private role", organization_name="Other",
        start_date="2024-01-01",
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    updated = client.patch(
        f"/api/v1/career/experiences/{own.id}/",
        {"role_title": "Software developer"},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.json()["role_title"] == "Software developer"
    assert client.delete(f"/api/v1/career/experiences/{foreign.id}/").status_code == 404
    assert client.delete(f"/api/v1/career/experiences/{own.id}/").status_code == 204
    own.refresh_from_db()
    assert own.deleted_at is not None


@pytest.mark.django_db
def test_career_project_update_and_delete_are_owner_scoped():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-project-crud-owner@example.com")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-project-crud-other@example.com")
    own = CareerProject.objects.create(user=owner, title="My portfolio")
    foreign = CareerProject.objects.create(user=other, title="Other portfolio")
    client = APIClient()
    client.force_authenticate(user=owner)

    updated = client.patch(
        f"/api/v1/career/projects/{own.id}/",
        {"summary": "Updated project summary"},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.json()["summary"] == "Updated project summary"
    assert client.delete(f"/api/v1/career/projects/{foreign.id}/").status_code == 404
    assert client.delete(f"/api/v1/career/projects/{own.id}/").status_code == 204
    own.refresh_from_db()
    assert own.deleted_at is not None


@pytest.mark.django_db
def test_career_project_sharing_requires_explicit_owner_grant_and_active_membership():
    from apps.career.models import CareerProjectShareEvent, CareerProjectShareGrant
    from apps.organizations.services import OrganizationService

    owner = NexoraUser.objects.create(
        status=NexoraUser.Status.ACTIVE, email="career-share-owner@example.com", display_name="Project Owner"
    )
    organization = OrganizationService.create_organization(name="Hiring Organization", created_by=owner)
    project = CareerProject.objects.create(
        user=owner, title="Private portfolio project", summary="Selected summary",
        role="Contributor", skills=["Python"], visibility=CareerProject.Visibility.UNLISTED,
    )
    client = APIClient()
    client.force_authenticate(user=owner)

    shared = client.post(
        f"/api/v1/career/projects/{project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    assert shared.status_code == 201
    grant_id = shared.json()["id"]
    assert CareerProjectShareGrant.objects.filter(
        id=grant_id, owner=owner, project=project, organization=organization, revoked_at__isnull=True
    ).exists()
    assert CareerProjectShareEvent.objects.filter(grant_id=grant_id, action="shared", actor=owner).count() == 1

    repeated = client.post(
        f"/api/v1/career/projects/{project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    assert repeated.status_code == 200
    assert repeated.json()["id"] == grant_id
    assert CareerProjectShareEvent.objects.filter(grant_id=grant_id).count() == 1

    org_client = APIClient()
    org_client.force_authenticate(user=owner)
    visible = org_client.get(
        f"/api/v1/career/organizations/{organization.id}/shared-projects/"
    )
    assert visible.status_code == 200
    assert len(visible.json()) == 1
    assert visible.json()[0]["title"] == "Private portfolio project"
    assert visible.json()[0]["owner_display_name"] == "Project Owner"


@pytest.mark.django_db
def test_career_project_share_revocation_removes_future_org_access_and_retains_audit():
    from apps.career.models import CareerProjectShareEvent
    from apps.organizations.services import OrganizationService

    owner = NexoraUser.objects.create(
        status=NexoraUser.Status.ACTIVE, email="career-revoke-owner@example.com", display_name="Owner"
    )
    organization = OrganizationService.create_organization(name="Revocation Org", created_by=owner)
    project = CareerProject.objects.create(user=owner, title="Shared then revoked")
    client = APIClient()
    client.force_authenticate(user=owner)

    shared = client.post(
        f"/api/v1/career/projects/{project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    grant_id = shared.json()["id"]
    revoked = client.delete(
        f"/api/v1/career/projects/{project.id}/shares/{grant_id}/"
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None

    org_read = client.get(
        f"/api/v1/career/organizations/{organization.id}/shared-projects/"
    )
    assert org_read.status_code == 200
    assert org_read.json() == []
    events = list(CareerProjectShareEvent.objects.filter(grant_id=grant_id).order_by("occurred_at"))
    assert [event.action for event in events] == ["shared", "revoked"]


@pytest.mark.django_db
def test_career_project_unlisted_visibility_does_not_grant_other_org_access():
    from apps.organizations.services import MembershipService, OrganizationService

    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-unlisted-owner@example.com")
    outsider = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-unlisted-outsider@example.com")
    organization = OrganizationService.create_organization(name="Unlisted Isolation Org", created_by=owner)
    MembershipService.add_user(user=outsider, organization_id=organization.id)
    CareerProject.objects.create(
        user=owner, title="Unlisted but not shared", visibility=CareerProject.Visibility.UNLISTED
    )
    client = APIClient()
    client.force_authenticate(user=outsider)

    response = client.get(f"/api/v1/career/organizations/{organization.id}/shared-projects/")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.django_db
def test_career_project_share_requires_owner_membership_and_foreign_user_cannot_revoke():
    from apps.organizations.services import OrganizationService

    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-no-membership@example.com")
    member = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, email="career-share-member@example.com")
    organization = OrganizationService.create_organization(name="Membership Guard Org", created_by=member)
    project = CareerProject.objects.create(user=owner, title="Not shareable to non-member")
    owner_client = APIClient()
    owner_client.force_authenticate(user=owner)

    denied = owner_client.post(
        f"/api/v1/career/projects/{project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    assert denied.status_code == 403

    member_project = CareerProject.objects.create(user=member, title="Member-owned project")
    member_client = APIClient()
    member_client.force_authenticate(user=member)
    shared = member_client.post(
        f"/api/v1/career/projects/{member_project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    assert shared.status_code == 201

    owner_client.force_authenticate(user=owner)
    forbidden = owner_client.delete(
        f"/api/v1/career/projects/{member_project.id}/shares/{shared.json()['id']}/"
    )
    assert forbidden.status_code == 404


@pytest.mark.django_db
def test_career_project_share_audit_events_reject_update_soft_delete_and_hard_delete():
    from django.core.exceptions import ValidationError

    from apps.career.models import CareerProjectShareEvent
    from apps.organizations.services import OrganizationService

    owner = NexoraUser.objects.create(
        status=NexoraUser.Status.ACTIVE, email="career-audit-owner@example.com"
    )
    organization = OrganizationService.create_organization(
        name="Career Audit Organization", created_by=owner
    )
    project = CareerProject.objects.create(user=owner, title="Audited project")
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.post(
        f"/api/v1/career/projects/{project.id}/shares/",
        {"organization_id": str(organization.id)},
        format="json",
    )
    assert response.status_code == 201
    event = CareerProjectShareEvent.objects.get(grant_id=response.json()["id"])

    event.action = CareerProjectShareEvent.Action.REVOKED
    with pytest.raises(ValidationError, match="append-only"):
        event.save()

    event.refresh_from_db()
    with pytest.raises(ValidationError, match="append-only"):
        event.soft_delete()
    with pytest.raises(ValidationError, match="cannot be deleted"):
        event.delete()

    assert CareerProjectShareEvent.objects.filter(id=event.id).exists()
