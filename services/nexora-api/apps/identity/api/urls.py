from django.urls import path

from apps.identity.api.session import IdentitySessionLogoutView, IdentitySessionView
from apps.identity.api.security import (
    IdentityDeviceTrustView, IdentityDevicesView, IdentityLoginHistoryView,
    IdentitySessionRevocationView, IdentitySessionRevokeView, IdentitySessionsView,
)

urlpatterns = [
    path("session/", IdentitySessionView.as_view(), name="identity-session"),
    path("session/logout/", IdentitySessionLogoutView.as_view(), name="identity-session-logout"),
    path("devices/", IdentityDevicesView.as_view(), name="identity-devices"),
    path("login-history/", IdentityLoginHistoryView.as_view(), name="identity-login-history"),
    path("devices/<uuid:device_id>/trust/", IdentityDeviceTrustView.as_view(), name="identity-device-trust"),
    path("devices/<uuid:device_id>/revoke/", IdentitySessionRevocationView.as_view(), name="identity-device-revoke"),
    path("sessions/", IdentitySessionsView.as_view(), name="identity-sessions"),
    path("sessions/<uuid:session_id>/revoke/", IdentitySessionRevokeView.as_view(), name="identity-session-revoke"),
    path("sessions/revoke-all/", IdentitySessionRevocationView.as_view(), name="identity-sessions-revoke-all"),
]
