from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from apps.identity.models import IdentityLoginEvent, IdentitySession, NexoraUser
from apps.identity.services.device_security import record_security_event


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


class IdentitySessionLogoutView(APIView):
    authentication_classes = (FirebaseIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        session = getattr(request, "nexora_session", None) or request.auth
        if not isinstance(session, IdentitySession) or session.user_id != request.user.id:
            return Response(
                {"detail": "An active NEXORA session is required."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        with transaction.atomic():
            session = IdentitySession.objects.select_for_update().get(pk=session.pk, user=request.user)
            if session.revoked_at is None:
                session.revoked_at = timezone.now()
                session.save(update_fields=["revoked_at", "updated_at"])
                record_security_event(
                    user=request.user, device=session.device,
                    event_type=IdentityLoginEvent.Type.SESSION_REVOKED,
                    metadata={"scope": "logout", "session_id": str(session.id)},
                )
        return Response({"status": "signed_out", "scope": "current_nexora_session"})
