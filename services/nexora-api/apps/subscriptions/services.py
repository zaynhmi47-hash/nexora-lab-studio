from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.exceptions import ConflictException, ValidationException
from apps.subscriptions.models import BillingEvent


@dataclass(frozen=True)
class NormalizedBillingEvent:
    event_id: str
    event_type: str


class BillingEventVerifier(Protocol):
    """Provider adapter contract. Implementations must verify signatures over raw bytes."""

    provider_key: str

    def verify(self, *, raw_body: bytes, headers: dict[str, str]) -> NormalizedBillingEvent:
        """Raise an exception when the signature or provider payload is invalid."""
        ...


@transaction.atomic
def ingest_verified_billing_event(
    *,
    verifier: BillingEventVerifier,
    raw_body: bytes,
    headers: dict[str, str],
) -> tuple[BillingEvent, bool]:
    """
    Verify first, then persist a minimal event receipt.

    The raw payload and request headers are deliberately not stored. Provider-specific
    adapters are responsible for signature verification and extracting stable event IDs.
    Returns (event, created); duplicate delivery is idempotent.
    """
    provider = verifier.provider_key.strip().lower()
    if not provider or len(provider) > 32:
        raise ValidationException("Billing provider key is invalid.")
    try:
        normalized = verifier.verify(raw_body=raw_body, headers=headers)
    except Exception as exc:
        raise ValidationException("Billing event signature or payload verification failed.") from exc

    event_id = normalized.event_id.strip()
    event_type = normalized.event_type.strip()
    if not event_id or len(event_id) > 255 or not event_type or len(event_type) > 120:
        raise ValidationException("Verified billing event identity is invalid.")

    digest = hashlib.sha256(raw_body).hexdigest()
    try:
        event, created = BillingEvent.objects.get_or_create(
            provider=provider,
            event_id=event_id,
            defaults={
                "event_type": event_type,
                "payload_sha256": digest,
                "status": BillingEvent.Status.VERIFIED,
                "verified_at": timezone.now(),
            },
        )
    except IntegrityError:
        event = BillingEvent.objects.select_for_update().get(provider=provider, event_id=event_id)
        created = False

    if not created and (
        event.payload_sha256 != digest or event.event_type != event_type
    ):
        raise ConflictException("Provider event ID was reused with different content.")
    return event, created


@transaction.atomic
def mark_billing_event_processed(*, event_id, provider: str) -> BillingEvent:
    """Internal worker transition; does not itself activate or modify a subscription."""
    event = BillingEvent.objects.select_for_update().get(provider=provider, event_id=event_id)
    if event.status == BillingEvent.Status.PROCESSED:
        return event
    if event.status != BillingEvent.Status.VERIFIED:
        raise ValidationException("Only verified billing events can be processed.")
    event.status = BillingEvent.Status.PROCESSED
    event.processed_at = timezone.now()
    try:
        event.save(update_fields=["status", "processed_at", "updated_at"])
    except ValidationError as exc:
        raise ValidationException("Billing event state is invalid.") from exc
    return event
