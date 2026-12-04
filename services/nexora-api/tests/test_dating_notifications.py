import pytest
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.dating_social_professional.api import NotificationView
from apps.dating_social_professional.models import DatingNotification
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_user_can_mark_only_one_owned_notification_as_read():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Recipient")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Other")
    target = DatingNotification.objects.create(
        recipient=user, type=DatingNotification.Type.MESSAGE,
        title="New message", body="You have a message.",
    )
    untouched = DatingNotification.objects.create(
        recipient=user, type=DatingNotification.Type.MATCH,
        title="New match", body="You have a match.",
    )
    private = DatingNotification.objects.create(
        recipient=other, type=DatingNotification.Type.SAFETY,
        title="Private", body="Private notification.",
    )

    request = APIRequestFactory().post(
        "/api/v1/dating/notifications/",
        {"notification_id": str(target.id)}, format="json",
    )
    force_authenticate(request, user=user)
    response = NotificationView.as_view()(request)

    assert response.status_code == 200
    target.refresh_from_db()
    untouched.refresh_from_db()
    private.refresh_from_db()
    assert target.read_at is not None
    assert untouched.read_at is None
    assert private.read_at is None


@pytest.mark.django_db
def test_marking_another_users_notification_returns_not_found():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Recipient")
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Other")
    notification = DatingNotification.objects.create(
        recipient=other, type=DatingNotification.Type.MESSAGE,
        title="Private", body="Not yours.",
    )
    request = APIRequestFactory().post(
        "/api/v1/dating/notifications/",
        {"notification_id": str(notification.id)}, format="json",
    )
    force_authenticate(request, user=user)
    response = NotificationView.as_view()(request)
    assert response.status_code == 404
    notification.refresh_from_db()
    assert notification.read_at is None


@pytest.mark.django_db
def test_invalid_notification_id_is_rejected():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE, display_name="Recipient")
    request = APIRequestFactory().post(
        "/api/v1/dating/notifications/",
        {"notification_id": "not-a-uuid"}, format="json",
    )
    force_authenticate(request, user=user)
    response = NotificationView.as_view()(request)
    assert response.status_code == 400
