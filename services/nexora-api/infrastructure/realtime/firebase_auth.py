from __future__ import annotations


from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser

from apps.identity.services.identity_service import IdentityService
from infrastructure.firebase.registry import FirebaseProviderRegistry


class FirebaseWebSocketAuthMiddleware:
    """Authenticate sockets using the same Firebase bearer token as REST."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode("latin1")
        token = ""
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        user = await self._authenticate(token) if token else AnonymousUser()
        child_scope = dict(scope)
        child_scope["user"] = user
        # Keep the verified credential only in this connection scope so the consumer
        # can re-check Firebase revocation during long-lived socket sessions.
        child_scope["firebase_id_token"] = token or None
        return await self.app(child_scope, receive, send)

    @database_sync_to_async
    def _authenticate(self, token):
        try:
            return IdentityService(FirebaseProviderRegistry().identity()).authenticate_token(token)
        except Exception:
            return AnonymousUser()
