import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.health.models import HealthAccessAuditEvent, HealthProfile
from apps.health.services.access_grants import grant_profile_access
from apps.identity.models import NexoraUser


def make_user(email):
    return NexoraUser.objects.create(email=email, status=NexoraUser.Status.ACTIVE)


def medication_payload(**overrides):
    payload = {
        "name": "Vitamin D",
        "active_ingredient": "Cholecalciferol",
        "dosage": "1000 IU",
        "route": "oral",
        "frequency": "daily",
        "schedule_times": ["08:00"],
        "instructions": "Diminum setelah makan",
        "start_date": "2026-11-30",
        "source_type": "self_reported",
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_owner_can_create_update_and_read_medications_with_audit():
    owner = make_user("medication-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="My Health")
    client = APIClient()
    client.force_authenticate(user=owner)

    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(),
        format="json",
    )
    assert created.status_code == 201
    medication_id = created.data["data"]["id"]
    assert created.data["data"]["scheduleTimes"] == ["08:00"]

    updated = client.patch(
        f"/api/v1/health/profiles/{profile.pk}/medications/{medication_id}/",
        {"status": "paused", "end_date": "2026-12-31"},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.data["data"]["status"] == "paused"

    listed = client.get(f"/api/v1/health/profiles/{profile.pk}/medications/")
    assert listed.status_code == 200
    assert listed.data["data"][0]["id"] == medication_id
    actions = set(HealthAccessAuditEvent.objects.filter(profile=profile).values_list("action", flat=True))
    assert {"medication.created", "medication.updated", "medication.read"}.issubset(actions)


@pytest.mark.django_db
def test_medication_schedule_and_date_validation():
    owner = make_user("medication-validation@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="My Health")
    client = APIClient()
    client.force_authenticate(user=owner)

    invalid_schedule = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(schedule_times=["25:90"]),
        format="json",
    )
    assert invalid_schedule.status_code == 400

    invalid_dates = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(end_date="2026-11-01"),
        format="json",
    )
    assert invalid_dates.status_code == 400


@pytest.mark.django_db
def test_owner_can_log_taken_and_skipped_doses_once_per_schedule():
    owner = make_user("medication-dose-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="My Health")
    client = APIClient()
    client.force_authenticate(user=owner)

    created = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(),
        format="json",
    )
    medication_id = created.data["data"]["id"]
    scheduled_for = timezone.now().replace(second=0, microsecond=0).isoformat()

    taken = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/{medication_id}/doses/",
        {"scheduled_for": scheduled_for, "status": "taken", "taken_at": timezone.now().isoformat()},
        format="json",
    )
    assert taken.status_code == 201
    assert taken.data["data"]["status"] == "taken"

    duplicate = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/{medication_id}/doses/",
        {"scheduled_for": scheduled_for, "status": "taken", "taken_at": timezone.now().isoformat()},
        format="json",
    )
    assert duplicate.status_code == 400

    history = client.get(f"/api/v1/health/profiles/{profile.pk}/medications/{medication_id}/doses/")
    assert history.status_code == 200
    assert len(history.data["data"]) == 1
    assert HealthAccessAuditEvent.objects.filter(profile=profile, action="dose.logged").exists()


@pytest.mark.django_db
def test_unrelated_user_cannot_read_or_write_medications():
    owner = make_user("medication-private-owner@example.com")
    stranger = make_user("medication-stranger@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Private")
    client = APIClient()
    client.force_authenticate(user=stranger)

    assert client.get(f"/api/v1/health/profiles/{profile.pk}/medications/").status_code == 404
    assert client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(),
        format="json",
    ).status_code == 404


@pytest.mark.django_db
def test_delegated_medication_access_requires_matching_scope():
    owner = make_user("medication-delegation-owner@example.com")
    caregiver = make_user("medication-delegation-caregiver@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Shared")
    grant_profile_access(
        actor=owner,
        profile_id=profile.pk,
        grantee_id=caregiver.pk,
        scopes=["medications.read"],
        policy_version="v1",
    )
    client = APIClient()
    client.force_authenticate(user=caregiver)

    assert client.get(f"/api/v1/health/profiles/{profile.pk}/medications/").status_code == 200
    denied = client.post(
        f"/api/v1/health/profiles/{profile.pk}/medications/",
        medication_payload(),
        format="json",
    )
    assert denied.status_code == 404

@pytest.mark.django_db
def test_weekly_medication_requires_days_and_time_and_serializes_iso_weekdays():
    owner = make_user("medication-weekly-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Weekly schedule")
    client = APIClient()
    client.force_authenticate(user=owner)
    endpoint = f"/api/v1/health/profiles/{profile.pk}/medications/"

    missing_days = client.post(
        endpoint,
        medication_payload(frequency="weekly", schedule_times=["08:30"]),
        format="json",
    )
    assert missing_days.status_code == 400
    assert "days_of_week" in missing_days.data

    missing_time = client.post(
        endpoint,
        medication_payload(frequency="weekly", days_of_week=[1, 3, 5], schedule_times=[]),
        format="json",
    )
    assert missing_time.status_code == 400
    assert "schedule_times" in missing_time.data

    duplicate_days = client.post(
        endpoint,
        medication_payload(frequency="weekly", days_of_week=[1, 1], schedule_times=["08:30"]),
        format="json",
    )
    assert duplicate_days.status_code == 400

    created = client.post(
        endpoint,
        medication_payload(frequency="weekly", days_of_week=[1, 3, 5], schedule_times=["08:30"]),
        format="json",
    )
    assert created.status_code == 201
    assert created.data["data"]["daysOfWeek"] == [1, 3, 5]
    assert created.data["data"]["scheduleTimes"] == ["08:30"]


@pytest.mark.django_db
def test_fixed_daily_frequencies_require_matching_number_of_times():
    owner = make_user("medication-frequency-owner@example.com")
    profile = HealthProfile.objects.create(owner=owner, display_name="Frequency validation")
    client = APIClient()
    client.force_authenticate(user=owner)
    endpoint = f"/api/v1/health/profiles/{profile.pk}/medications/"

    cases = [
        ("daily", ["08:00", "20:00"], 400),
        ("twice_daily", ["08:00"], 400),
        ("twice_daily", ["08:00", "20:00"], 201),
        ("three_times_daily", ["08:00", "13:00"], 400),
        ("three_times_daily", ["08:00", "13:00", "20:00"], 201),
    ]
    for frequency, times, expected_status in cases:
        response = client.post(endpoint, medication_payload(frequency=frequency, schedule_times=times), format="json")
        assert response.status_code == expected_status
