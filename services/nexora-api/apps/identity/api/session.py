from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from apps.identity.models import NexoraUser


class IdentitySessionView(APIView):
    """Return the internal NEXORA identity and server-side session state."""

    authentication_classes = (FirebaseIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user: NexoraUser = request.user
        session = getattr(request, "nexora_session", None)
        return Response({
            "data": {
                "id": str(user.id),
                "displayName": user.display_name or None,
                "email": user.email,
                "photoUrl": user.avatar_url or None,
            },
            "session": {
                "id": str(session.id),
                "provider": session.provider,
                "createdAt": session.created_at.isoformat(),
                "lastSeenAt": session.last_seen_at.isoformat(),
                "expiresAt": session.expires_at.isoformat(),
            } if session else None,
        })
