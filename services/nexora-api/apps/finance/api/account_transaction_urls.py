from django.urls import path
from apps.finance.api.account_transaction_views import FinanceAccountTransactionAPIView

urlpatterns = [
    path("<uuid:account_id>/transactions/", FinanceAccountTransactionAPIView.as_view(), name="finance-account-transactions"),
]
