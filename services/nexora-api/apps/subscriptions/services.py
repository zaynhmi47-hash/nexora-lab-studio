from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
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
        .filter(
            user=user,
            product__key=product_key,
            product__deleted_at__isnull=True,
        )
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
        .filter(
            # No end date means an explicitly perpetual grant; otherwise it must be in the future.
        )
        .filter(
            current_period_end__isnull=True
        )
        | AccountSubscription.objects.active().filter(
            user=user,
            status__in=(AccountSubscription.Status.ACTIVE, AccountSubscription.Status.TRIALING),
            starts_at__lte=now,
            current_period_end__gt=now,
            plan__status="active",
            plan__deleted_at__isnull=True,
        )
    ).select_related("plan").order_by("-starts_at").first()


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
