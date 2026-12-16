from django.test import Client
from django.urls import resolve

import pytest


@pytest.mark.parametrize("path", ["/", "/api/v1/", "/api/v1/docs/"])
def test_api_directory_pages_render_without_not_found(path):
    response = Client().get(path)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert b"Nexora API Directory" in response.content
    assert b"/api/v1/openapi.json" in response.content


def test_openapi_document_is_machine_readable_and_lists_core_routes():
    response = Client().get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    document = response.json()
    assert document["openapi"] == "3.0.3"
    assert "/api/v1/identity/session/" in document["paths"]
    assert "/api/v1/account/" in document["paths"]


def test_api_directory_does_not_replace_existing_api_routes():
    assert resolve("/api/v1/account/plans/").url_name == "subscription-plan-catalog"
    assert resolve("/api/v1/identity/session/").url_name == "identity-session"
