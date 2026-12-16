from datetime import datetime, timedelta, timezone as datetime_timezone

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.identity.models import IdentityDevice, IdentitySession
from apps.identity.services.device_security import fingerprint_hash, register_device


def resolve_identity_session(*, user, claims, device_id=None):
    try:
        auth_time = int(claims.claims.get("auth_time"))
    except (TypeError, ValueError):
        raise ValueError("The identity provider did not supply a valid auth_time claim.")
    if auth_time <= 0:
        raise ValueError("The identity provider did not supply a valid auth_time claim.")

    device = None
    if device_id:
        try:
            digest = fingerprint_hash(device_id)
        except ValueError as exc:
            raise ValueError("Invalid Nexora device identifier.") from exc
        device = IdentityDevice.objects.filter(
            user=user, fingerprint_hash=digest, deleted_at__isnull=True
        ).first()
        if device is None:
            device = register_device(user=user, device_id=device_id)
        if device.revoked_at is not None:
            raise PermissionError("This device has been revoked. Register a new device before signing in.")

    now = timezone.now()
    max_age = int(getattr(settings, "IDENTITY_SESSION_MAX_AGE_SECONDS", 30 * 86400))
    idle_age = int(getattr(settings, "IDENTITY_SESSION_IDLE_TIMEOUT_SECONDS", 7 * 86400))
    expires_at = datetime.fromtimestamp(auth_time, tz=datetime_timezone.utc) + timedelta(seconds=max_age)
    lookup = {"user": user, "provider": claims.provider, "auth_time": auth_time, "device": device}
    expired = False
    with transaction.atomic():
        try:
            session, _ = IdentitySession.objects.select_for_update().get_or_create(
                **lookup,
                defaults={
                    "provider_subject": claims.provider_subject,
                    "last_seen_at": now,
                    "expires_at": expires_at,
                },
            )
        except IntegrityError:
            session = IdentitySession.objects.select_for_update().get(**lookup)

        if session.provider_subject != claims.provider_subject:
            raise PermissionError("The identity session subject does not match.")
        if session.revoked_at is not None or session.deleted_at is not None:
            raise PermissionError("This Nexora session has been revoked.")
        if now >= session.expires_at or now - session.last_seen_at > timedelta(seconds=idle_age):
            session.revoked_at = now
            session.save(update_fields=["revoked_at", "updated_at"])
            expired = True
        else:
            session.last_seen_at = now
            session.save(update_fields=["last_seen_at", "updated_at"])
    if expired:
        raise PermissionError("This Nexora session has expired. Sign in again.")
    return session
