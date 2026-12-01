from django.urls import path

from apps.finance.api.account_transaction_views import FinanceAccountTransactionAPIView
from apps.finance.api.ledger_views import FinanceAccountJournalAPIView, FinanceAccountLedgerAPIView, FinanceAccountTrialBalanceAPIView
from apps.finance.api.financial_report_views import FinanceBalanceSheetAPIView, FinanceCashFlowAPIView, FinanceIncomeStatementAPIView
from apps.finance.api.reversal_views import FinanceTransactionReversalAPIView
from apps.finance.api.exchange_rate_views import FinanceAccountExchangeRateAPIView
from apps.finance.api.reconciliation_views import FinanceAutoReconcileAPIView, FinanceManualReconcileAPIView, FinanceReconciliationAPIView, FinanceReconciliationEventsAPIView, FinanceStatementCSVImportAPIView, FinanceStatementCSVPreviewAPIView, FinanceStatementImportCancelAPIView, FinanceStatementOFXPreviewAPIView, FinanceStatementOFXImportAPIView

urlpatterns = [
    path("<uuid:account_id>/exchange-rates/", FinanceAccountExchangeRateAPIView.as_view(), name="finance-account-exchange-rates"),
    path("<uuid:account_id>/transactions/", FinanceAccountTransactionAPIView.as_view(), name="finance-account-transactions"),
    path("<uuid:account_id>/transactions/<uuid:transaction_id>/reverse/", FinanceTransactionReversalAPIView.as_view(), name="finance-transaction-reversal"),
    path("<uuid:account_id>/ledger-accounts/", FinanceAccountLedgerAPIView.as_view(), name="finance-account-ledger-accounts"),
    path("<uuid:account_id>/journals/", FinanceAccountJournalAPIView.as_view(), name="finance-account-journals"),
    path("<uuid:account_id>/trial-balance/", FinanceAccountTrialBalanceAPIView.as_view(), name="finance-account-trial-balance"),
    path("<uuid:account_id>/reports/income-statement/", FinanceIncomeStatementAPIView.as_view(), name="finance-income-statement"),
    path("<uuid:account_id>/reports/balance-sheet/", FinanceBalanceSheetAPIView.as_view(), name="finance-balance-sheet"),
    path("<uuid:account_id>/reports/cash-flow/", FinanceCashFlowAPIView.as_view(), name="finance-cash-flow"),
    path("<uuid:account_id>/statement-imports/", FinanceReconciliationAPIView.as_view(), name="finance-statement-imports"),
    path("<uuid:account_id>/statement-imports/csv-preview/", FinanceStatementCSVPreviewAPIView.as_view(), name="finance-statement-csv-preview"),
    path("<uuid:account_id>/statement-imports/csv/", FinanceStatementCSVImportAPIView.as_view(), name="finance-statement-csv-import"),
    path("<uuid:account_id>/statement-imports/ofx-preview/", FinanceStatementOFXPreviewAPIView.as_view(), name="finance-statement-ofx-preview"),
    path("<uuid:account_id>/statement-imports/ofx/", FinanceStatementOFXImportAPIView.as_view(), name="finance-statement-ofx-import"),
    path("<uuid:account_id>/statement-imports/<uuid:import_id>/cancel/", FinanceStatementImportCancelAPIView.as_view(), name="finance-statement-import-cancel"),
    path("<uuid:account_id>/reconcile/auto/", FinanceAutoReconcileAPIView.as_view(), name="finance-auto-reconcile"),
    path("<uuid:account_id>/statement-lines/<uuid:statement_line_id>/match/", FinanceManualReconcileAPIView.as_view(), name="finance-manual-reconcile"),
    path("<uuid:account_id>/statement-lines/<uuid:statement_line_id>/events/", FinanceReconciliationEventsAPIView.as_view(), name="finance-reconciliation-events"),
]
