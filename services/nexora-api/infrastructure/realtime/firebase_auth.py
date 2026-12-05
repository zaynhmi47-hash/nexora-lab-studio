from __future__ import annotations

from urllib.parse import parse_qs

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
        if not token:
            query = parse_qs(scope.get("query_string", b"").decode("ascii", errors="ignore"))
            token = (query.get("access_token") or [""])[0]
        user = await self._authenticate(token) if token else AnonymousUser()
        child_scope = dict(scope)
        child_scope["user"] = user
        return await self.app(child_scope, receive, send)

    @database_sync_to_async
    def _authenticate(self, token):
        try:
            return IdentityService(FirebaseProviderRegistry().identity()).authenticate_token(token)
        except Exception:
            return AnonymousUser()
