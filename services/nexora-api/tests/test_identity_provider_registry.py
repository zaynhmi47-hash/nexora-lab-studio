import pytest
from django.test import override_settings

from infrastructure.identity.registry import IdentityProviderRegistry


class FakeIdentityProvider:
    def verify_token(self, token):
        raise NotImplementedError

    def revoke_session(self, provider_subject):
        raise NotImplementedError


def test_registry_loads_configured_provider_factory():
    with override_settings(IDENTITY_PROVIDER="tests.test_identity_provider_registry.FakeIdentityProvider"):
        provider = IdentityProviderRegistry().identity()

    assert isinstance(provider, FakeIdentityProvider)


def test_registry_rejects_invalid_provider_contract():
    with override_settings(IDENTITY_PROVIDER="tests.test_identity_provider_registry.object"):
        with pytest.raises((TypeError, ImportError)):
            IdentityProviderRegistry().identity()
