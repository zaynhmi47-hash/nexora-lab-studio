from __future__ import annotations

from typing import Any

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from apps.core.exceptions import AuthenticationException
from apps.identity.services import IdentityService
from infrastructure.common.exceptions import ProviderAuthenticationError, ProviderUnavailableError
from infrastructure.identity.registry import IdentityProviderRegistry


class NexoraIdentityAuthentication(BaseAuthentication):
    """Verify a configured provider token and enforce a NEXORA-owned session."""

    keyword = b"bearer"

    def __init__(self, provider: Any = None):
        self.provider = provider

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != self.keyword:
            raise AuthenticationFailed("Invalid authorization header.")
        try:
            token = parts[1].decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Invalid authorization header.") from exc
        if not token:
            raise AuthenticationFailed("Invalid bearer token.")

        provider = self.provider or IdentityProviderRegistry().identity()
        try:
            device_id = request.META.get("HTTP_X_NEXORA_DEVICE_ID")
            user = IdentityService(provider).authenticate_token(token, device_id=device_id)
        except (ProviderAuthenticationError, AuthenticationException) as exc:
            raise AuthenticationFailed("Authentication credentials were not accepted.") from exc
        except ProviderUnavailableError as exc:
            raise AuthenticationFailed("Identity provider is temporarily unavailable.") from exc
        request.nexora_session = getattr(user, "_nexora_session", None)
        return user, request.nexora_session


FirebaseIdentityAuthentication = NexoraIdentityAuthentication
