from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.exceptions import ConflictException, NotFoundException, ValidationException
from apps.identity.models import NexoraUser
from apps.products.models import Product
from apps.subscriptions.models import AccountProductLink, AccountSubscription, PlanCapability


@transaction.atomic
def link_application(*, user: NexoraUser, product_key: str) -> AccountProductLink:
    if user.deleted_at is not None or user.status != NexoraUser.Status.ACTIVE:
        raise ValidationException("An active NEXORA account is required.")
    product = Product.objects.active().filter(key=product_key, status=Product.Status.ACTIVE).first()
    if product is None:
        raise NotFoundException("Application is not available.")
    link = AccountProductLink.objects.select_for_update().filter(user=user, product=product).first()
    if link is None:
        try:
            return AccountProductLink.objects.create(user=user, product=product)
        except IntegrityError as exc:
            raise ConflictException("Application link changed concurrently. Refresh and retry.") from exc
    if link.status == AccountProductLink.Status.LINKED:
        return link
    link.status = AccountProductLink.Status.LINKED
    link.linked_at = timezone.now()
    link.unlinked_at = None
    try:
        link.save()
    except ValidationError as exc:
        raise ValidationException("Application link is invalid.", details=exc.message_dict) from exc
    return link


@transaction.atomic
def unlink_application(*, user: NexoraUser, product_key: str) -> AccountProductLink:
    link = (
        AccountProductLink.objects.select_for_update()
        .select_related("product")
        .filter(user=user, product__key=product_key, product__deleted_at__isnull=True)
        .first()
    )
    if link is None:
        raise NotFoundException("Application link not found.")
    if link.status == AccountProductLink.Status.UNLINKED:
        return link
    link.status = AccountProductLink.Status.UNLINKED
    link.unlinked_at = timezone.now()
    link.save(update_fields=["status", "unlinked_at", "updated_at"])
    return link


def get_account_subscription(user: NexoraUser) -> AccountSubscription | None:
    now = timezone.now()
    return (
        AccountSubscription.objects.active()
        .filter(
            user=user,
            status__in=(AccountSubscription.Status.ACTIVE, AccountSubscription.Status.TRIALING),
            starts_at__lte=now,
            plan__status="active",
            plan__deleted_at__isnull=True,
        )
        .filter(Q(current_period_end__isnull=True) | Q(current_period_end__gt=now))
        .select_related("plan")
        .order_by("-starts_at")
        .first()
    )


def get_entitlements_for_product(*, subscription: AccountSubscription | None, product: Product) -> list[dict]:
    if subscription is None or not subscription.grants_access:
        return []
    rows = (
        PlanCapability.objects.active()
        .filter(
            plan=subscription.plan,
            enabled=True,
            product_capability__product=product,
            product_capability__status="active",
            product_capability__deleted_at__isnull=True,
            product_capability__product__status="active",
            product_capability__product__deleted_at__isnull=True,
            product_capability__capability__status="active",
            product_capability__capability__deleted_at__isnull=True,
        )
        .select_related("product_capability__capability")
        .order_by("product_capability__capability__key")
    )
    return [{
        "key": row.product_capability.capability.key,
        "name": row.product_capability.capability.name,
        "limits": row.limits,
    } for row in rows]


import hashlib
from dataclasses import dataclass
from typing import Protocol

from apps.subscriptions.models import BillingEvent


@dataclass(frozen=True)
class NormalizedBillingEvent:
    event_id: str
    event_type: str


class BillingEventVerifier(Protocol):
    """Provider adapter must verify signatures against the untouched request body."""
    provider_key: str

    def verify(self, *, raw_body: bytes, headers: dict[str, str]) -> NormalizedBillingEvent:
        ...


@transaction.atomic
def ingest_verified_billing_event(*, verifier: BillingEventVerifier, raw_body: bytes, headers: dict[str, str]) -> tuple[BillingEvent, bool]:
    provider = verifier.provider_key.strip().lower()
    if not provider or len(provider) > 32:
        raise ValidationException("Billing provider key is invalid.")
    try:
        normalized = verifier.verify(raw_body=raw_body, headers=headers)
    except Exception as exc:
        raise ValidationException("Billing event signature or payload verification failed.") from exc

    event_id, event_type = normalized.event_id.strip(), normalized.event_type.strip()
    if not event_id or len(event_id) > 255 or not event_type or len(event_type) > 120:
        raise ValidationException("Verified billing event identity is invalid.")
    digest = hashlib.sha256(raw_body).hexdigest()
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
    if not created and (event.payload_sha256 != digest or event.event_type != event_type):
        raise ConflictException("Provider event ID was reused with different content.")
    return event, created


@transaction.atomic
def mark_billing_event_processed(*, event_id: str, provider: str) -> BillingEvent:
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
