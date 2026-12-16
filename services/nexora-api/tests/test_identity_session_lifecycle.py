import time

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.identity.models import IdentityDevice, IdentitySession, NexoraUser
from apps.identity.services.device_security import register_device
from apps.identity.services.session_lifecycle import resolve_identity_session
from infrastructure.identity.ports.identity_provider import IdentityClaims


def _claims(auth_time=None):
    return IdentityClaims(
        provider="firebase", provider_subject="firebase-session-user",
        claims={"auth_time": auth_time or int(time.time())},
    )


@pytest.mark.django_db
def test_session_is_created_and_reused_for_same_provider_authentication_and_device():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    device_id = "session-device-identifier-123"
    first = resolve_identity_session(user=user, claims=_claims(), device_id=device_id)
    second = resolve_identity_session(user=user, claims=_claims(first.auth_time), device_id=device_id)
    assert first.pk == second.pk
    assert IdentitySession.objects.filter(user=user).count() == 1
    assert first.device_id is not None


@pytest.mark.django_db
def test_revoked_device_cannot_establish_a_nexora_session():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    device_id = "revoked-session-device-123"
    device = register_device(user=user, device_id=device_id)
    device.revoked_at = device.created_at
    device.save(update_fields=["revoked_at"])
    with pytest.raises(PermissionError):
        resolve_identity_session(user=user, claims=_claims(), device_id=device_id)


@pytest.mark.django_db
def test_revoked_session_is_rejected_on_next_authentication():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    session = resolve_identity_session(user=user, claims=_claims(), device_id="active-session-device-123")
    session.revoked_at = session.created_at
    session.save(update_fields=["revoked_at"])
    with pytest.raises(PermissionError):
        resolve_identity_session(
            user=user, claims=_claims(session.auth_time), device_id="active-session-device-123"
        )


@pytest.mark.django_db
def test_expired_session_is_marked_revoked_before_authentication_is_rejected():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    session = resolve_identity_session(user=user, claims=_claims(), device_id="expired-session-device-123")
    session.expires_at = session.created_at
    session.save(update_fields=["expires_at"])
    with pytest.raises(PermissionError):
        resolve_identity_session(
            user=user, claims=_claims(session.auth_time), device_id="expired-session-device-123"
        )
    session.refresh_from_db()
    assert session.revoked_at is not None


@pytest.mark.django_db
def test_session_revoke_api_is_scoped_to_authenticated_user():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    own = resolve_identity_session(user=user, claims=_claims(), device_id="own-session-device-identifier")
    foreign = resolve_identity_session(user=other, claims=_claims(), device_id="foreign-session-device-identifier")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(reverse("identity-session-revoke", kwargs={"session_id": foreign.id}))
    assert response.status_code == 404
    response = client.post(reverse("identity-session-revoke", kwargs={"session_id": own.id}))
    assert response.status_code == 200
    own.refresh_from_db()
    assert own.revoked_at is not None


@pytest.mark.django_db
def test_device_revoke_also_revokes_only_sessions_for_that_device():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    first_id = "first-session-device-identifier"
    second_id = "second-session-device-identifier"
    first = resolve_identity_session(user=user, claims=_claims(), device_id=first_id)
    second = resolve_identity_session(user=user, claims=_claims(), device_id=second_id)
    first_device = IdentityDevice.objects.get(pk=first.device_id)
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(reverse("identity-device-revoke", kwargs={"device_id": first_device.id}))
    assert response.status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.revoked_at is not None
    assert second.revoked_at is None


@pytest.mark.django_db
def test_revoke_all_sessions_does_not_revoke_registered_devices():
    from unittest.mock import patch

    from apps.identity.models import IdentityProviderAccount

    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    device = register_device(user=user, device_id="keep-device-after-revoke-all")
    IdentityProviderAccount.objects.create(
        user=user, provider="firebase", provider_subject="firebase-revoke-all-subject"
    )
    client = APIClient()
    client.force_authenticate(user=user)
    with patch("apps.identity.api.security.IdentityProviderRegistry") as registry:
        response = client.post(reverse("identity-sessions-revoke-all"))
    assert response.status_code == 200
    device.refresh_from_db()
    assert device.revoked_at is None


@pytest.mark.django_db
def test_logout_revokes_only_the_current_nexora_session():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    current = resolve_identity_session(user=user, claims=_claims(), device_id="logout-current-device-identifier")
    other = resolve_identity_session(
        user=user, claims=_claims(), device_id="logout-other-device-identifier"
    )
    client = APIClient()
    client.force_authenticate(user=user, auth=current)
    response = client.post(reverse("identity-session-logout"))
    assert response.status_code == 200
    current.refresh_from_db()
    other.refresh_from_db()
    assert current.revoked_at is not None
    assert other.revoked_at is None
