import pytest
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.dating_social_professional.api import ProfileMediaView
from apps.dating_social_professional.models import DatingProfile, DatingProfileMedia
from apps.identity.models import NexoraUser


def _profile_owner():
    user = NexoraUser.objects.create(
        status=NexoraUser.Status.ACTIVE, display_name="Gallery owner"
    )
    profile = DatingProfile.objects.create(user=user, display_name="Gallery owner")
    return user, profile


@pytest.mark.django_db
def test_first_profile_media_is_primary_and_media_order_is_server_assigned():
    user, profile = _profile_owner()
    factory = APIRequestFactory()

    first_request = factory.post(
        f"/api/v1/dating/profile/{profile.id}/media/",
        {"url": "https://cdn.example.com/first.jpg", "media_type": "image", "sort_order": 9, "is_primary": False},
        format="json",
    )
    force_authenticate(first_request, user=user)
    first_response = ProfileMediaView.as_view()(first_request, profile_id=profile.id)
    assert first_response.status_code == 201
    first = DatingProfileMedia.objects.get(id=first_response.data["id"])
    assert first.sort_order == 0
    assert first.is_primary is True
    profile.refresh_from_db()
    assert profile.photo_url == first.url

    second_request = factory.post(
        f"/api/v1/dating/profile/{profile.id}/media/",
        {"url": "https://cdn.example.com/second.jpg", "media_type": "image", "sort_order": 0, "is_primary": False},
        format="json",
    )
    force_authenticate(second_request, user=user)
    second_response = ProfileMediaView.as_view()(second_request, profile_id=profile.id)
    second = DatingProfileMedia.objects.get(id=second_response.data["id"])
    assert second_response.status_code == 201
    assert second.sort_order == 1
    assert second.is_primary is False


@pytest.mark.django_db
def test_unsetting_primary_promotes_another_active_photo():
    user, profile = _profile_owner()
    first = DatingProfileMedia.objects.create(
        profile=profile, url="https://cdn.example.com/first.jpg", sort_order=0, is_primary=True,
    )
    second = DatingProfileMedia.objects.create(
        profile=profile, url="https://cdn.example.com/second.jpg", sort_order=1, is_primary=False,
    )
    request = APIRequestFactory().patch(
        f"/api/v1/dating/profile/{profile.id}/media/",
        {"media_id": str(first.id), "is_primary": False},
        format="json",
    )
    force_authenticate(request, user=user)
    response = ProfileMediaView.as_view()(request, profile_id=profile.id)

    assert response.status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    profile.refresh_from_db()
    assert first.is_primary is False
    assert second.is_primary is True
    assert profile.photo_url == second.url


@pytest.mark.django_db
def test_deleting_primary_photo_compacts_gallery_and_promotes_first_remaining():
    user, profile = _profile_owner()
    first = DatingProfileMedia.objects.create(
        profile=profile, url="https://cdn.example.com/first.jpg", sort_order=0, is_primary=True,
    )
    second = DatingProfileMedia.objects.create(
        profile=profile, url="https://cdn.example.com/second.jpg", sort_order=1, is_primary=False,
    )
    third = DatingProfileMedia.objects.create(
        profile=profile, url="https://cdn.example.com/third.jpg", sort_order=2, is_primary=False,
    )
    request = APIRequestFactory().delete(
        f"/api/v1/dating/profile/{profile.id}/media/?media_id={first.id}",
    )
    force_authenticate(request, user=user)
    response = ProfileMediaView.as_view()(request, profile_id=profile.id)

    assert response.status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    third.refresh_from_db()
    profile.refresh_from_db()
    assert first.active is False
    assert second.sort_order == 0 and second.is_primary is True
    assert third.sort_order == 1 and third.is_primary is False
    assert profile.photo_url == second.url
