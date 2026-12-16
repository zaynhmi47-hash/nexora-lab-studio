"""Versioned API route composition."""
from django.urls import include, path
from django.http import JsonResponse

from api.v1.directory import api_directory
from api.v1.openapi import build_openapi_document


def openapi_json(request):
    return JsonResponse(build_openapi_document())


urlpatterns = [
    path("", api_directory, name="api-v1-directory"),
    path("docs/", api_directory, name="api-v1-docs"),
    path("openapi.json", openapi_json, name="api-v1-openapi"),
    path("", include("api.v1.urls_platform")),
    path("", include("api.v1.urls_health")),
    path("", include("api.v1.urls_learning")),
    path("", include("api.v1.urls_islamic")),
    path("", include("api.v1.urls_platform_domains")),
    path("", include("api.v1.urls_social")),
    path("", include("api.v1.urls_finance")),
]
