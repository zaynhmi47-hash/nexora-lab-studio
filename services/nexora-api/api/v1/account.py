from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.capabilities.models import Capability, ProductCapability
from apps.identity.authentication import NexoraIdentityAuthentication
from apps.identity.models import IdentityProviderAccount, NexoraUser
from apps.products.models import Product
from apps.subscriptions.models import AccountProductLink
from apps.subscriptions.services import get_account_subscription, get_entitlements_for_product


class CurrentAccountControlView(APIView):
    """Read-only bootstrap for the central NEXORA account and app catalog."""

    authentication_classes = (NexoraIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user: NexoraUser = request.user
        identities = IdentityProviderAccount.objects.filter(
            user=user, deleted_at__isnull=True
        ).order_by("provider", "created_at")
        products = list(Product.objects.active().filter(
            status=Product.Status.ACTIVE
        ).order_by("name", "key"))
        product_capabilities = (
            ProductCapability.objects.active()
            .filter(
                product__in=products,
                product__status=Product.Status.ACTIVE,
                product__deleted_at__isnull=True,
                capability__status=Capability.Status.ACTIVE,
                capability__deleted_at__isnull=True,
                status=ProductCapability.Status.ACTIVE,
            )
            .select_related("product", "capability")
            .order_by("product__key", "capability__key")
        )
        capabilities_by_product: dict[str, list[dict]] = {}
        for relation in product_capabilities:
            capabilities_by_product.setdefault(str(relation.product_id), []).append({
                "key": relation.capability.key,
                "name": relation.capability.name,
            })
        links = {
            str(link.product_id): link
            for link in AccountProductLink.objects.active().filter(user=user, product__in=products)
        }
        subscription = get_account_subscription(user)

        return Response({
            "account": {
                "id": str(user.id),
                "displayName": user.display_name or None,
                "email": user.email,
                "avatarUrl": user.avatar_url or None,
                "status": user.status,
                "locale": user.locale,
                "timezone": user.timezone,
            },
            "identities": [{
                "provider": identity.provider,
                "email": identity.email,
                "emailVerified": identity.email_verified,
                "lastVerifiedAt": identity.last_verified_at.isoformat() if identity.last_verified_at else None,
            } for identity in identities],
            "applications": [{
                "key": product.key,
                "name": product.name,
                "description": product.description,
                "version": product.version or None,
                "capabilities": capabilities_by_product.get(str(product.id), []),
                "link": {
                    "status": links[str(product.id)].status if str(product.id) in links else "not_linked",
                    "linkedAt": links[str(product.id)].linked_at.isoformat() if str(product.id) in links else None,
                },
                "entitlements": get_entitlements_for_product(subscription=subscription, product=product),
            } for product in products],
            "subscription": {
                "status": subscription.status if subscription else "not_subscribed",
                "plan": {
                    "key": subscription.plan.key,
                    "name": subscription.plan.name,
                    "billingInterval": subscription.plan.billing_interval,
                } if subscription else None,
                "periodEnd": subscription.current_period_end.isoformat() if subscription and subscription.current_period_end else None,
                "source": (subscription.source or None) if subscription else None,
            },
        })
