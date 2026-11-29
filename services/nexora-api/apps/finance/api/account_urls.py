from django.urls import path
from apps.finance.api.account_views import FinanceAccountListCreateView
urlpatterns = [path("", FinanceAccountListCreateView.as_view(), name="finance-account-list-create")]
