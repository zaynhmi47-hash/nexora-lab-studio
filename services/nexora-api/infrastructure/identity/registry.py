from __future__ import annotations

from django.conf import settings
from django.utils.module_loading import import_string

from infrastructure.identity.ports.identity_provider import IdentityProvider


class IdentityProviderRegistry:
    """Build the configured identity adapter without coupling domain services to a vendor.

    IDENTITY_PROVIDER accepts "firebase" for the built-in Firebase adapter or a
    dotted import path to a zero-argument provider factory/class implementing
    IdentityProvider. Custom adapters must be registered through deployment
    configuration, never selected from an untrusted request value.
    """

    def identity(self) -> IdentityProvider:
        configured = getattr(settings, "IDENTITY_PROVIDER", "firebase")
        if configured == "firebase":
            from infrastructure.firebase.registry import FirebaseProviderRegistry

            return FirebaseProviderRegistry().identity()
        if not isinstance(configured, str) or not configured.strip():
            raise RuntimeError("IDENTITY_PROVIDER must be a provider name or dotted import path.")

        factory = import_string(configured)
        provider = factory() if callable(factory) else factory
        if not callable(getattr(provider, "verify_token", None)):
            raise TypeError("Configured identity provider must implement verify_token().")
        if not callable(getattr(provider, "revoke_session", None)):
            raise TypeError("Configured identity provider must implement revoke_session().")
        return provider
