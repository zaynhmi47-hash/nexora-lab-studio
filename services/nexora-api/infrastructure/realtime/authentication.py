from __future__ import annotations

from channels.db import database_sync_to_async
from django.db import close_old_connections

from apps.identity.services.identity_service import IdentityService
from infrastructure.firebase.registry import FirebaseProviderRegistry


@database_sync_to_async
def _resolve_user(token: str):
    close_old_connections()
    try:
        provider = FirebaseProviderRegistry().identity()
        return IdentityService(provider).authenticate_token(token)
    except Exception:
        return None
    finally:
        close_old_connections()


class NexoraFirebaseAuthMiddleware:
    """Authenticate WebSocket handshakes with the same verified Firebase ID token."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode("utf-8", errors="ignore")
        scheme, _, token = authorization.partition(" ")
        scope["user"] = await _resolve_user(token.strip()) if scheme.lower() == "bearer" and token.strip() else None
        return await self.app(scope, receive, send)


def NexoraFirebaseAuthStack(app):
    return NexoraFirebaseAuthMiddleware(app)
