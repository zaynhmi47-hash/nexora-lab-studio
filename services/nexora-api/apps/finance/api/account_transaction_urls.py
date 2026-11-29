from django.urls import path
from apps.finance.api.account_transaction_views import FinanceAccountTransactionAPIView
from apps.finance.api.reversal_views import FinanceTransactionReversalAPIView
from apps.finance.api.ledger_views import FinanceAccountLedgerAPIView
from apps.finance.api.ledger_reporting_views import FinanceAccountLedgerReportsAPIView

urlpatterns = [
    path("<uuid:account_id>/ledger/", FinanceAccountLedgerAPIView.as_view(), name="finance-account-ledger"),
    path("<uuid:account_id>/reports/", FinanceAccountLedgerReportsAPIView.as_view(), name="finance-account-ledger-reports"),
    path("<uuid:account_id>/transactions/", FinanceAccountTransactionAPIView.as_view(), name="finance-account-transactions"),
    path("<uuid:account_id>/transactions/<uuid:transaction_id>/reverse/", FinanceTransactionReversalAPIView.as_view(), name="finance-transaction-reversal"),
]
