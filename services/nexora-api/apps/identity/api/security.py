from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.models import IdentityDevice, IdentityLoginEvent, IdentityProviderAccount
from apps.identity.services.device_security import (
    mark_device_trusted,
    record_security_event,
    register_device,
)
from infrastructure.firebase.registry import FirebaseProviderRegistry


class DeviceRegistrationSerializer(serializers.Serializer):
    device_id = serializers.CharField(min_length=16, max_length=256, trim_whitespace=True)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    platform = serializers.ChoiceField(
        choices=IdentityDevice.Platform.choices, required=False, default=IdentityDevice.Platform.OTHER
    )


class DevicePushTokenSerializer(serializers.Serializer):
    device_id = serializers.CharField(min_length=16, max_length=256, trim_whitespace=True)
    push_token = serializers.CharField(min_length=20, max_length=4096, trim_whitespace=True)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    platform = serializers.ChoiceField(choices=(("android", "Android"), ("ios", "iOS")))


def _serialize_device(device):
    return {
        "id": str(device.id),
        "display_name": device.display_name,
        "platform": device.platform,
        "first_seen_at": device.first_seen_at.isoformat(),
        "last_seen_at": device.last_seen_at.isoformat(),
        "trusted_at": device.trusted_at.isoformat() if device.trusted_at else None,
        "revoked_at": device.revoked_at.isoformat() if device.revoked_at else None,
        "is_currently_revoked": device.revoked_at is not None,
        "push_enabled": bool(device.push_enabled and device.push_token_ciphertext),
        "push_token_updated_at": device.push_token_updated_at.isoformat() if device.push_token_updated_at else None,
    }


class IdentityDevicesView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        devices = IdentityDevice.objects.filter(
            user=request.user, deleted_at__isnull=True
        ).order_by("-last_seen_at")
        return Response({"items": [_serialize_device(device) for device in devices]})

    def post(self, request):
        serializer = DeviceRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            device = register_device(
                user=request.user,
                device_id=serializer.validated_data["device_id"],
                display_name=serializer.validated_data.get("display_name", ""),
                platform=serializer.validated_data.get("platform", IdentityDevice.Platform.OTHER),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"data": _serialize_device(device)}, status=status.HTTP_201_CREATED)


class IdentityDevicePushTokenView(APIView):
    """Register or disable the current user's FCM token without exposing it again."""

    permission_classes = (IsAuthenticated,)

    def post(self, request):
        serializer = DevicePushTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        encryption_key = getattr(settings, "NEXORA_PUSH_TOKEN_ENCRYPTION_KEY", "")
        if not encryption_key:
            return Response(
                {"detail": "Push token encryption is not configured on this API."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            from cryptography.fernet import Fernet
            cipher = Fernet(encryption_key.encode("ascii"))
            token = serializer.validated_data["push_token"]
            encrypted = cipher.encrypt(token.encode("utf-8")).decode("ascii")
        except (ImportError, ValueError, UnicodeEncodeError):
            return Response(
                {"detail": "Push token encryption is unavailable or misconfigured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        from django.utils.crypto import salted_hmac
        token_hash = salted_hmac(
            "nexora.identity.push-token.v1", token, secret=settings.SECRET_KEY, algorithm="sha256"
        ).hexdigest()
        from apps.identity.services.device_security import fingerprint_hash
        try:
            device_digest = fingerprint_hash(serializer.validated_data["device_id"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            collision = IdentityDevice.objects.filter(
                push_token_hash=token_hash, push_enabled=True, deleted_at__isnull=True
            ).exclude(user=request.user, fingerprint_hash=device_digest).exists()
            if collision:
                return Response(
                    {"detail": "This push token is already registered to another device."},
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                device = register_device(
                    user=request.user,
                    device_id=serializer.validated_data["device_id"],
                    display_name=serializer.validated_data.get("display_name", ""),
                    platform=serializer.validated_data["platform"],
                )
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            device.push_token_ciphertext = encrypted
            device.push_token_hash = token_hash
            device.push_token_updated_at = timezone.now()
            device.push_enabled = True
            device.save(update_fields=[
                "push_token_ciphertext", "push_token_hash", "push_token_updated_at",
                "push_enabled", "updated_at",
            ])
        return Response({"data": _serialize_device(device)}, status=status.HTTP_200_OK)

    def delete(self, request):
        device_id = request.data.get("device_id")
        if not isinstance(device_id, str) or not device_id:
            return Response({"detail": "device_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        from apps.identity.services.device_security import fingerprint_hash
        try:
            digest = fingerprint_hash(device_id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        updated = IdentityDevice.objects.filter(
            user=request.user, fingerprint_hash=digest, deleted_at__isnull=True
        ).update(
            push_token_ciphertext="", push_token_hash="", push_enabled=False,
            push_token_updated_at=timezone.now(), updated_at=timezone.now(),
        )
        if not updated:
            return Response({"detail": "Device not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "disabled"})


class IdentityDeviceTrustView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, device_id):
        device = IdentityDevice.objects.filter(
            id=device_id, user=request.user, deleted_at__isnull=True
        ).first()
        if not device:
            return Response({"detail": "Device not found."}, status=status.HTTP_404_NOT_FOUND)
        provider_account = IdentityProviderAccount.objects.filter(
            user=request.user, provider="firebase", deleted_at__isnull=True
        ).first()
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


class IdentitySessionRevocationView(APIView):
    permission_classes = (IsAuthenticated,)

    @staticmethod
    def _revoke_provider_sessions(user):
        account = IdentityProviderAccount.objects.filter(
            user=user, provider="firebase", deleted_at__isnull=True
        ).first()
        if account is None:
            return False
        FirebaseProviderRegistry().identity().revoke_session(account.provider_subject)
        return True

    def post(self, request, device_id=None):
        device = None
        if device_id is not None:
            device = IdentityDevice.objects.filter(
                id=device_id, user=request.user, deleted_at__isnull=True
            ).first()
            if not device:
                return Response({"detail": "Device not found."}, status=status.HTTP_404_NOT_FOUND)

        try:
            revoked = self._revoke_provider_sessions(request.user)
        except Exception:
            return Response(
                {"detail": "The identity provider could not revoke sessions. No local device state was changed."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not revoked:
            return Response(
                {"detail": "No revocable Firebase identity is linked to this account."},
                status=status.HTTP_409_CONFLICT,
            )

        now = timezone.now()
        with transaction.atomic():
            if device is not None:
                device.revoked_at = now
                device.push_token_ciphertext = ""
                device.push_token_hash = ""
                device.push_enabled = False
                device.save(update_fields=[
                    "revoked_at", "push_token_ciphertext", "push_token_hash", "push_enabled", "updated_at"
                ])
                record_security_event(
                    user=request.user,
                    device=device,
                    event_type=IdentityLoginEvent.Type.DEVICE_REVOKED,
                    metadata={"scope": "all_firebase_sessions"},
                )
            else:
                IdentityDevice.objects.filter(user=request.user, deleted_at__isnull=True).update(
                    push_token_ciphertext="", push_token_hash="", push_enabled=False,
                    updated_at=now,
                )
                record_security_event(
                    user=request.user,
                    event_type=IdentityLoginEvent.Type.ALL_SESSIONS_REVOKED,
                    metadata={"provider": "firebase"},
                )
        return Response({
            "status": "revoked",
            "scope": "all_firebase_sessions",
            "message": "Firebase refresh tokens for this account were revoked. Sign in again on devices that should remain active.",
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
            "event_type": event.event_type,
            "occurred_at": event.occurred_at.isoformat(),
            "device": {
                "display_name": event.device.display_name,
                "platform": event.device.platform,
            } if event.device else None,
        } for event in events]})
