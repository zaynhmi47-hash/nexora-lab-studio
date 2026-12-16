import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.capabilities.models import Capability, ProductCapability
from apps.identity.models import IdentityProviderAccount, NexoraUser
from apps.products.models import Product


@pytest.mark.django_db
def test_account_control_returns_only_authenticated_user_account_and_safe_identity_fields():
    user = NexoraUser.objects.create(
        email="owner@example.com",
        display_name="Nexora Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    IdentityProviderAccount.objects.create(
        user=user,
        provider="firebase",
        provider_subject="private-provider-subject",
        email="owner@example.com",
        email_verified=True,
        claims={"access_token": "must-never-be-returned"},
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get(reverse("account-control"))

    assert response.status_code == 200
    payload = response.json()
    assert payload["account"]["id"] == str(user.id)
    assert payload["identities"] == [{
        "provider": "firebase",
        "email": "owner@example.com",
        "emailVerified": True,
        "lastVerifiedAt": None,
    }]
    assert "private-provider-subject" not in response.content.decode()
    assert "must-never-be-returned" not in response.content.decode()
    assert payload["subscription"] == {
        "status": "not_configured",
        "plan": None,
        "source": None,
    }


@pytest.mark.django_db
def test_account_control_lists_active_app_catalog_and_capabilities_without_granting_entitlements():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    product = Product.objects.create(
        key="dignity",
        name="Dignity",
        status=Product.Status.ACTIVE,
    )
    capability = Capability.objects.create(
        key="learning",
        name="Learning",
        status=Capability.Status.ACTIVE,
    )
    ProductCapability.objects.create(product=product, capability=capability)
    Product.objects.create(
        key="retired-app",
        name="Retired App",
        status=Product.Status.INACTIVE,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get(reverse("account-control"))

    assert response.status_code == 200
    applications = response.json()["applications"]
    assert [item["key"] for item in applications] == ["dignity"]
    assert applications[0]["capabilities"] == [{"key": "learning", "name": "Learning"}]
    assert applications[0]["link"] == {"status": "not_configured"}
    assert applications[0]["entitlement"] == {
        "status": "not_configured",
        "plan": None,
    }


@pytest.mark.django_db
def test_account_control_requires_authentication():
    response = APIClient().get(reverse("account-control"))
    assert response.status_code == 401
