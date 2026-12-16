"""Versioned API route composition.

Each route module owns a bounded group of endpoints. Keep this file as a
registry only; domain view imports belong in their respective route modules.
"""
from django.urls import include, path

urlpatterns = [
    path("", include("api.v1.urls_platform")),
    path("", include("api.v1.urls_health")),
    path("", include("api.v1.urls_learning")),
    path("", include("api.v1.urls_islamic")),
    path("", include("api.v1.urls_platform_domains")),
    path("", include("api.v1.urls_social")),
    path("", include("api.v1.urls_finance")),
]
