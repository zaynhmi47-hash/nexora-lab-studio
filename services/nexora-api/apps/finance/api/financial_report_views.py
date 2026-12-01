from rest_framework import serializers

from apps.core.api.response import success_response
from apps.finance.api.ledger_views import FinanceAccountLedgerAPIView
from apps.finance.services.financial_reports_service import FinanceFinancialReportsService


class FinanceReportPeriodQuerySerializer(serializers.Serializer):
    start_date = serializers.DateField()
    end_date = serializers.DateField()

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "End date must be on or after start date."})
        return attrs


class FinanceReportAsOfQuerySerializer(serializers.Serializer):
    as_of = serializers.DateField()


class FinanceIncomeStatementAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        query = FinanceReportPeriodQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = FinanceFinancialReportsService.income_statement(account=account, **query.validated_data)
        return success_response(data)


class FinanceBalanceSheetAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        query = FinanceReportAsOfQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = FinanceFinancialReportsService.balance_sheet(account=account, **query.validated_data)
        return success_response(data)


class FinanceCashFlowAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        query = FinanceReportPeriodQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = FinanceFinancialReportsService.cash_flow(account=account, **query.validated_data)
        return success_response(data)
