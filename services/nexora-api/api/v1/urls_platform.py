from django.urls import include, path

from api.v1.account import CurrentAccountControlView
from api.v1.app_state import CurrentAppStateView
from api.v1.health import HealthView, LivenessView, ReadinessView
from api.v1.identity import CurrentIdentityView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("health/live/", LivenessView.as_view(), name="health-live"),
    path("health/ready/", ReadinessView.as_view(), name="health-ready"),
    path("identity/", include("apps.identity.api.urls")),
    path("identity/me/", CurrentIdentityView.as_view(), name="identity-me"),
    path("account/", CurrentAccountControlView.as_view(), name="account-control"),
    path("account/", include("apps.subscriptions.urls")),
    path("app-state/", CurrentAppStateView.as_view(), name="app-state"),
]
