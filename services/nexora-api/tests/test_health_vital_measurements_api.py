import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.health.models import HealthAccessAuditEvent, HealthProfile
from apps.health.services.access_grants import grant_profile_access
from apps.identity.models import NexoraUser


def make_user(email):
    return NexoraUser.objects.create(email=email, status=NexoraUser.Status.ACTIVE)


def vital_payload(**overrides):
    payload = {
        "metric": "blood_pressure",
        "value": "120",
        "secondary_value": "80",
        "unit": "mmHg",
        "measured_at": timezone.now().isoformat(),
        "source_type": "self_reported",
        "source_label": "Manual cuff",
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_owner_can_create_and_read_vitals_with_audit():
    owner = make_user("vitals-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="My Health")
    client = APIClient()
    client.force_authenticate(user=owner)

    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/vitals/",
        vital_payload(),
        format="json",
    )
    assert created.status_code == 201
    assert created.data["data"]["secondaryValue"] == "80.00"

    listed = client.get(f"/api/v1/health/profiles/{profile.pk}/vitals/")
    assert listed.status_code == 200
    assert len(listed.data["data"]) == 1
    actions = HealthAccessAuditEvent.objects.filter(profile=profile).values_list("action", flat=True)
    assert set(actions) == {"vital.created", "vital.read"}


@pytest.mark.django_db
def test_unrelated_user_cannot_read_or_create_vitals():
    owner = make_user("vitals-owner@example.com")
    stranger = make_user("vitals-stranger@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Private")
    client = APIClient()
    client.force_authenticate(user=stranger)

    assert client.get(f"/api/v1/health/profiles/{profile.pk}/vitals/").status_code == 404
    assert client.post(
        f"/api/v1/health/profiles/{profile.pk}/vitals/",
        vital_payload(),
        format="json",
    ).status_code == 404


@pytest.mark.django_db
def test_delegated_vitals_access_requires_matching_scope_and_consent():
    owner = make_user("vitals-owner@example.com")
    caregiver = make_user("vitals-caregiver@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Shared")
    grant_profile_access(
        actor=owner,
        profile_id=profile.pk,
        grantee_id=caregiver.pk,
        scopes=["vitals.read"],
        policy_version="v1",
    )
    client = APIClient()
    client.force_authenticate(user=caregiver)

    denied = client.post(
        f"/api/v1/health/profiles/{profile.pk}/vitals/",
        vital_payload(),
        format="json",
    )
    assert denied.status_code == 404
    assert client.get(f"/api/v1/health/profiles/{profile.pk}/vitals/").status_code == 200


@pytest.mark.django_db
def test_blood_pressure_requires_diastolic_and_valid_unit():
    owner = make_user("vitals-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="My Health")
    client = APIClient()
    client.force_authenticate(user=owner)

    missing_secondary = client.post(
        f"/api/v1/health/profiles/{profile.pk}/vitals/",
        vital_payload(secondary_value=None),
        format="json",
    )
    assert missing_secondary.status_code == 400

    wrong_unit = client.post(
        f"/api/v1/health/profiles/{profile.pk}/vitals/",
        vital_payload(unit="bpm"),
        format="json",
    )
    assert wrong_unit.status_code == 400
