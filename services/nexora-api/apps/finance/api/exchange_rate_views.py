from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from apps.access.services import authorize
from apps.core.api.response import success_response
from apps.finance.api.exchange_rate_serializers import (
    FinanceExchangeRateCreateSerializer,
    FinanceExchangeRateSerializer,
)
from apps.finance.api.ledger_views import FinanceAccountLedgerAPIView
from apps.finance.models import FinanceExchangeRate
from apps.finance.services.exchange_rate_service import FinanceExchangeRateService


class FinanceAccountExchangeRateAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        records = FinanceExchangeRate.objects.filter(
            account=account,
        ).select_related("recorded_by").order_by("-observed_at", "-created_at")
        return success_response(FinanceExchangeRateSerializer(records, many=True).data)

    def post(self, request, account_id):
        account = self._account(request, account_id)
        if account.ownership_type == account.OwnershipType.BUSINESS:
            decision = authorize(
                user=request.user,
                organization=account.organization,
                permission_code="finance.write",
            )
            if not decision.allowed:
                raise PermissionDenied("Finance exchange-rate write access is denied.")

        serializer = FinanceExchangeRateCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        snapshot = FinanceExchangeRateService.record_rate(
            **serializer.validated_data,
            account=account,
            actor=request.user,
        )
        return success_response(FinanceExchangeRateSerializer(snapshot).data, status=201)
