from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.models import (
    IdentityDevice, IdentityLoginEvent, IdentityProviderAccount, IdentitySession,
)
from apps.identity.services.device_security import mark_device_trusted, record_security_event, register_device
from infrastructure.identity.registry import IdentityProviderRegistry


class DeviceRegistrationSerializer(serializers.Serializer):
    device_id = serializers.CharField(min_length=16, max_length=256, trim_whitespace=True)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    platform = serializers.ChoiceField(
        choices=IdentityDevice.Platform.choices, required=False, default=IdentityDevice.Platform.OTHER
    )


def _serialize_device(device):
    return {
        "id": str(device.id), "display_name": device.display_name, "platform": device.platform,
        "first_seen_at": device.first_seen_at.isoformat(), "last_seen_at": device.last_seen_at.isoformat(),
        "trusted_at": device.trusted_at.isoformat() if device.trusted_at else None,
        "revoked_at": device.revoked_at.isoformat() if device.revoked_at else None,
        "is_currently_revoked": device.revoked_at is not None,
    }


def _serialize_session(session):
    return {
        "id": str(session.id), "provider": session.provider,
        "device": str(session.device_id) if session.device_id else None,
        "created_at": session.created_at.isoformat(),
        "last_seen_at": session.last_seen_at.isoformat(),
        "expires_at": session.expires_at.isoformat(),
        "revoked_at": session.revoked_at.isoformat() if session.revoked_at else None,
        "is_current": False,
    }


class IdentityDevicesView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        devices = IdentityDevice.objects.filter(user=request.user, deleted_at__isnull=True).order_by("-last_seen_at")
        return Response({"items": [_serialize_device(device) for device in devices]})

    def post(self, request):
        serializer = DeviceRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            device = register_device(
                user=request.user, device_id=serializer.validated_data["device_id"],
                display_name=serializer.validated_data.get("display_name", ""),
                platform=serializer.validated_data.get("platform", IdentityDevice.Platform.OTHER),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"data": _serialize_device(device)}, status=status.HTTP_201_CREATED)


class IdentityDeviceTrustView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, device_id):
        device = IdentityDevice.objects.filter(id=device_id, user=request.user, deleted_at__isnull=True).first()
        if not device:
            return Response({"detail": "Device not found."}, status=status.HTTP_404_NOT_FOUND)
        provider_account = IdentityProviderAccount.objects.filter(
            user=request.user, deleted_at__isnull=True
        ).order_by("-last_verified_at").first()
        auth_time = (provider_account.claims or {}).get("auth_time") if provider_account else None
        try:
            auth_age = timezone.now().timestamp() - float(auth_time)
        except (TypeError, ValueError):
            auth_age = None
        if auth_age is None or auth_age < -60 or auth_age > 600:
            return Response(
                {"detail": "Recent reauthentication is required before trusting a device."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            device = mark_device_trusted(user=request.user, device=device)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"data": _serialize_device(device)})


class IdentitySessionsView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        sessions = IdentitySession.objects.filter(
            user=request.user, deleted_at__isnull=True
        ).select_related("device").order_by("-last_seen_at")
        current_id = getattr(getattr(request, "nexora_session", None), "id", None)
        items = [_serialize_session(session) for session in sessions]
        for item in items:
            item["is_current"] = item["id"] == str(current_id) if current_id else False
        return Response({"items": items})


class IdentitySessionRevokeView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, session_id):
        session = IdentitySession.objects.filter(
            id=session_id, user=request.user, deleted_at__isnull=True
        ).first()
        if session is None:
            return Response({"detail": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
        if session.revoked_at is None:
            session.revoked_at = timezone.now()
            session.save(update_fields=["revoked_at", "updated_at"])
            record_security_event(
                user=request.user, device=session.device,
                event_type=IdentityLoginEvent.Type.ALL_SESSIONS_REVOKED,
                metadata={"scope": "single_nexora_session", "session_id": str(session.id)},
            )
        return Response({"status": "revoked", "scope": "single_nexora_session"})


class IdentitySessionRevocationView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, device_id=None):
        if device_id is not None:
            device = IdentityDevice.objects.filter(
                id=device_id, user=request.user, deleted_at__isnull=True
            ).first()
            if not device:
                return Response({"detail": "Device not found."}, status=status.HTTP_404_NOT_FOUND)
            if device.revoked_at is not None:
                return Response({"status": "already_revoked", "scope": "nexora_device"})
            now = timezone.now()
            with transaction.atomic():
                device.revoked_at = now
                device.save(update_fields=["revoked_at", "updated_at"])
                IdentitySession.objects.filter(
                    user=request.user, device=device, revoked_at__isnull=True, deleted_at__isnull=True
                ).update(revoked_at=now, updated_at=now)
                record_security_event(
                    user=request.user, device=device,
                    event_type=IdentityLoginEvent.Type.DEVICE_REVOKED,
                    metadata={"scope": "nexora_device"},
                )
            return Response({
                "status": "revoked", "scope": "nexora_device",
                "provider_session_revoked": False,
                "message": "NEXORA sessions on this device are revoked. Other devices remain active.",
            })

        account = IdentityProviderAccount.objects.filter(
            user=request.user, deleted_at__isnull=True
        ).order_by("-last_verified_at").first()
        if account is None:
            return Response(
                {"detail": "No linked identity provider account was found."},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            IdentityProviderRegistry().identity().revoke_session(account.provider_subject)
        except Exception:
            return Response(
                {"detail": "The identity provider could not revoke sessions. No local session state was changed."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        now = timezone.now()
        with transaction.atomic():
            IdentitySession.objects.filter(
                user=request.user, revoked_at__isnull=True, deleted_at__isnull=True
            ).update(revoked_at=now, updated_at=now)
            IdentityDevice.objects.filter(
                user=request.user, revoked_at__isnull=True, deleted_at__isnull=True
            ).update(revoked_at=now, updated_at=now)
            record_security_event(
                user=request.user, event_type=IdentityLoginEvent.Type.ALL_SESSIONS_REVOKED,
                metadata={"provider": account.provider, "scope": "all_provider_sessions"},
            )
        return Response({
            "status": "revoked", "scope": "all_provider_sessions", "provider": account.provider,
            "message": "All provider and NEXORA sessions were revoked. Sign in again to create a new session.",
        })


class IdentityLoginHistoryView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        try:
            limit = min(100, max(1, int(request.query_params.get("limit", "30"))))
        except (TypeError, ValueError):
            return Response({"detail": "limit must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        events = IdentityLoginEvent.objects.filter(
            user=request.user, deleted_at__isnull=True
        ).select_related("device").order_by("-occurred_at")[:limit]
        return Response({"items": [{
            "event_type": event.event_type, "occurred_at": event.occurred_at.isoformat(),
            "device": {"display_name": event.device.display_name, "platform": event.device.platform}
            if event.device else None,
        } for event in events]})
