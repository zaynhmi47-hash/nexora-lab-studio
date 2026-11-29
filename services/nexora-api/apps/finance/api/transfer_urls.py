from django.urls import path

from apps.finance.api.transfer_views import FinanceTransferAPIView

urlpatterns = [
    path("", FinanceTransferAPIView.as_view(), name="finance-account-transfer"),
]
