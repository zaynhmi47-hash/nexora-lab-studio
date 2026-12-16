from django.urls import path

from apps.subscriptions.api import AccountApplicationLinkView, AccountSubscriptionView, SubscriptionPlanCatalogView

urlpatterns = [
    path("plans/", SubscriptionPlanCatalogView.as_view(), name="subscription-plan-catalog"),
    path("subscription/", AccountSubscriptionView.as_view(), name="account-subscription"),
    path("applications/<slug:product_key>/link/", AccountApplicationLinkView.as_view(), name="account-application-link"),
]
