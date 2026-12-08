import pytest
from rest_framework.test import APIClient

from apps.control_plane.models import ControlPlanePrincipal, ControlPlaneRole
from apps.identity.models import NexoraUser


@pytest.mark.django_db
def test_mobile_overview_requires_authenticated_identity():
    response = APIClient().get("/api/v1/control-center/overview/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_mobile_overview_requires_enabled_operator_principal():
    user = NexoraUser.objects.create(
        email="not-operator@example.com",
        display_name="Not an operator",
        status=NexoraUser.Status.ACTIVE,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/overview/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_overview_rejects_disabled_operator():
    user = NexoraUser.objects.create(
        email="disabled-operator@example.com",
        display_name="Disabled operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(
        user=user,
        enabled=False,
        role=ControlPlaneRole.OWNER,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/overview/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_overview_returns_minimal_operational_data(monkeypatch):
    from apps.control_plane import mobile_api

    user = NexoraUser.objects.create(
        email="office-owner@example.com",
        display_name="Office Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(
        user=user,
        enabled=True,
        role=ControlPlaneRole.OWNER,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    def diagnostic(**kwargs):
        return {
            "status": "healthy",
            "latency_ms": 1.5,
            "checked_at": kwargs["checked_at"],
            "details": {"internal": "must-not-leak"},
        }

    monkeypatch.setattr(mobile_api, "database_diagnostic", diagnostic)
    monkeypatch.setattr(mobile_api, "firebase_configuration_diagnostic", diagnostic)
    monkeypatch.setattr(mobile_api, "api_route_diagnostic", lambda routes, **kwargs: diagnostic(**kwargs))
    monkeypatch.setattr(mobile_api, "overall_operations_status", lambda diagnostics: "healthy")
    monkeypatch.setattr(
        mobile_api,
        "route_inventory",
        lambda: [{"route": "/api/v1/control-center/overview/"}],
    )
    monkeypatch.setattr(
        mobile_api,
        "application_snapshot",
        lambda routes: [{
            "id": "nexora-office",
            "name": "Nexora Office",
            "kind": "internal",
            "description": "Private operations center",
            "status": "active",
            "route_count": 1,
            "routes": routes,
        }],
    )

    response = client.get("/api/v1/control-center/overview/")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["operator"]["email"] == "office-owner@example.com"
    assert payload["operator"]["role"] == ControlPlaneRole.OWNER
    assert payload["applications"][0]["id"] == "nexora-office"
    assert payload["diagnostics"]["database"]["status"] == "healthy"
    assert "details" not in payload["diagnostics"]["database"]
    assert "must-not-leak" not in response.content.decode()
