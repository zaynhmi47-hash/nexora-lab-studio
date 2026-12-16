from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import NexoraException
from apps.core.api.response import error_response
from apps.identity.authentication import NexoraIdentityAuthentication
from apps.products.models import Product
from apps.subscriptions.models import AccountProductLink
from apps.subscriptions.services import get_account_subscription, get_entitlements_for_product, link_application, unlink_application


class AccountApplicationLinkView(APIView):
    authentication_classes = (NexoraIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def post(self, request, product_key):
        try:
            link = link_application(user=request.user, product_key=product_key)
        except NexoraException as exc:
            return error_response(exc.code, exc.message, details=exc.details, correlation_id=getattr(request, "correlation_id", None), status=exc.status_code)
        return Response({
            "application": link.product.key,
            "status": link.status,
            "linkedAt": link.linked_at.isoformat(),
        })

    def delete(self, request, product_key):
        try:
            link = unlink_application(user=request.user, product_key=product_key)
        except NexoraException as exc:
            return error_response(exc.code, exc.message, details=exc.details, correlation_id=getattr(request, "correlation_id", None), status=exc.status_code)
        return Response({
            "application": link.product.key,
            "status": link.status,
            "unlinkedAt": link.unlinked_at.isoformat() if link.unlinked_at else None,
        })


class SubscriptionPlanCatalogView(APIView):
    authentication_classes = (NexoraIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        from apps.subscriptions.models import Plan
        plans = Plan.objects.active().filter(status=Plan.Status.ACTIVE).order_by("price_minor", "name")
        return Response({"items": [{
            "key": plan.key,
            "name": plan.name,
            "description": plan.description,
            "billingInterval": plan.billing_interval,
            "priceMinor": plan.price_minor,
            "currency": plan.currency,
        } for plan in plans]})


class AccountSubscriptionView(APIView):
    authentication_classes = (NexoraIdentityAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        subscription = get_account_subscription(request.user)
        if subscription is None:
            return Response({"status": "not_subscribed", "plan": None, "periodEnd": None})
        return Response({
            "status": subscription.status,
            "plan": {
                "key": subscription.plan.key,
                "name": subscription.plan.name,
                "billingInterval": subscription.plan.billing_interval,
            },
            "periodEnd": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
            "cancelAtPeriodEnd": subscription.cancel_at_period_end,
            "source": subscription.source or None,
        })
