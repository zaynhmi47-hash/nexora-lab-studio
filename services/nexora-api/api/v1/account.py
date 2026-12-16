from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.capabilities.models import Capability, ProductCapability
from apps.identity.authentication import NexoraIdentityAuthentication
from apps.identity.models import IdentityProviderAccount, NexoraUser
from apps.products.models import Product


class CurrentAccountControlView(APIView):
    """Read-only bootstrap for the central NEXORA account and app catalog.

    Entitlements and app-link state are deliberately reported as unconfigured
    until their authoritative models and provisioning workflows exist.
    """

    authentication_classes = (NexoraIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user: NexoraUser = request.user
        identities = IdentityProviderAccount.objects.filter(
            user=user, deleted_at__isnull=True
        ).order_by("provider", "created_at")
        products = Product.objects.active().filter(
            status=Product.Status.ACTIVE
        ).order_by("name", "key")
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
                "lastVerifiedAt": (
                    identity.last_verified_at.isoformat()
                    if identity.last_verified_at else None
                ),
            } for identity in identities],
            "applications": [{
                "key": product.key,
                "name": product.name,
                "description": product.description,
                "version": product.version or None,
                "capabilities": capabilities_by_product.get(str(product.id), []),
                "link": {"status": "not_configured"},
                "entitlement": {"status": "not_configured", "plan": None},
            } for product in products],
            "subscription": {
                "status": "not_configured",
                "plan": None,
                "source": None,
            },
        })
