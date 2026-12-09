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


@pytest.mark.django_db
def test_mobile_principals_requires_authenticated_identity():
    response = APIClient().get("/api/v1/control-center/principals/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_mobile_principals_is_owner_only():
    user = NexoraUser.objects.create(
        email="office-auditor@example.com",
        display_name="Office Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(
        user=user,
        enabled=True,
        role=ControlPlaneRole.AUDITOR,
    )
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/principals/")
    assert response.status_code == 403
    assert response.json()["detail"] == "Owner permission is required to manage operators."


@pytest.mark.django_db
def test_mobile_principals_lists_operator_inventory_for_owner():
    owner = NexoraUser.objects.create(
        email="inventory-owner@example.com",
        display_name="Inventory Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    target = NexoraUser.objects.create(
        email="inventory-auditor@example.com",
        display_name="Inventory Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=target, role=ControlPlaneRole.AUDITOR, enabled=False)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.get("/api/v1/control-center/principals/")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["principals"]) == 2
    target_data = next(item for item in payload["principals"] if item["email"] == target.email)
    assert target_data["role"] == ControlPlaneRole.AUDITOR
    assert target_data["enabled"] is False
    assert {item["value"] for item in payload["roles"]} == set(ControlPlaneRole.values)
    assert "no-store" in response["Cache-Control"]


@pytest.mark.django_db
def test_mobile_principals_owner_can_change_role_and_enabled_status():
    owner = NexoraUser.objects.create(
        email="manager-owner@example.com",
        display_name="Manager Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    target = NexoraUser.objects.create(
        email="manager-target@example.com",
        display_name="Manager Target",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=target, role=ControlPlaneRole.AUDITOR, enabled=False)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.patch(
        "/api/v1/control-center/principals/",
        {"user_id": str(target.pk), "role": ControlPlaneRole.PLATFORM_ADMIN, "enabled": True},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["role"] == ControlPlaneRole.PLATFORM_ADMIN
    assert response.json()["enabled"] is True
    target.refresh_from_db()
    assert target.control_plane_principal.role == ControlPlaneRole.PLATFORM_ADMIN
    assert target.control_plane_principal.enabled is True

    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType

    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.PRINCIPAL_ROLE_CHANGED,
        actor=owner,
        target=target,
    ).exists()
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.PRINCIPAL_ENABLED,
        actor=owner,
        target=target,
    ).exists()


@pytest.mark.django_db
def test_mobile_principals_prevents_removing_last_active_owner():
    owner = NexoraUser.objects.create(
        email="last-owner@example.com",
        display_name="Last Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    client = APIClient()
    client.force_authenticate(user=owner)

    response = client.patch(
        "/api/v1/control-center/principals/",
        {"user_id": str(owner.pk), "enabled": False},
        format="json",
    )
    assert response.status_code == 400
    assert "At least one active Control Center owner" in response.json()["detail"]
    owner.refresh_from_db()
    assert owner.control_plane_principal.enabled is True


@pytest.mark.django_db
def test_mobile_principals_rejects_empty_or_unknown_update_fields():
    owner = NexoraUser.objects.create(
        email="validation-owner@example.com",
        display_name="Validation Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    target = NexoraUser.objects.create(
        email="validation-target@example.com",
        display_name="Validation Target",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=target, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=owner)

    empty = client.patch(
        "/api/v1/control-center/principals/",
        {"user_id": str(target.pk)},
        format="json",
    )
    unknown = client.patch(
        "/api/v1/control-center/principals/",
        {"user_id": str(target.pk), "is_superuser": True},
        format="json",
    )
    assert empty.status_code == 400
    assert unknown.status_code == 400


@pytest.mark.django_db
def test_mobile_security_requires_authenticated_identity():
    response = APIClient().get("/api/v1/control-center/security/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_mobile_security_requires_security_read_permission():
    user = NexoraUser.objects.create(
        email="platform-admin@example.com",
        display_name="Platform Admin",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.PLATFORM_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/security/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_security_returns_bounded_cross_account_events_and_devices():
    from django.utils import timezone

    from apps.identity.models import IdentityDevice, IdentityLoginEvent

    security_admin = NexoraUser.objects.create(
        email="security-admin@example.com",
        display_name="Security Admin",
        status=NexoraUser.Status.ACTIVE,
    )
    user = NexoraUser.objects.create(
        email="member@example.com",
        display_name="Member",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=security_admin, role=ControlPlaneRole.SECURITY_ADMIN)
    device = IdentityDevice.objects.create(
        user=user,
        fingerprint_hash="a" * 64,
        display_name="Android phone",
        platform=IdentityDevice.Platform.ANDROID,
        first_seen_at=timezone.now(),
        last_seen_at=timezone.now(),
    )
    IdentityLoginEvent.objects.create(
        user=user,
        device=device,
        event_type=IdentityLoginEvent.Type.LOGIN_VERIFIED,
        occurred_at=timezone.now(),
        metadata={"auth_time": 123456, "sign_in_provider": "password"},
    )
    client = APIClient()
    client.force_authenticate(user=security_admin)

    response = client.get("/api/v1/control-center/security/?limit=1")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["summary"]["active_devices"] == 1
    assert payload["summary"]["revoked_devices"] == 0
    assert len(payload["events"]) == 1
    assert payload["events"][0]["email"] == user.email
    assert payload["events"][0]["device"]["platform"] == IdentityDevice.Platform.ANDROID
    assert len(payload["devices"]) == 1
    assert payload["devices"][0]["email"] == user.email
    assert payload["devices"][0]["display_name"] == "Android phone"
    assert "metadata" not in payload["events"][0]
    assert "fingerprint_hash" not in response.content.decode()
    assert "auth_time" not in response.content.decode()


@pytest.mark.django_db
def test_mobile_security_rejects_invalid_event_limit():
    user = NexoraUser.objects.create(
        email="security-auditor@example.com",
        display_name="Security Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/security/?limit=invalid")
    assert response.status_code == 400



@pytest.mark.django_db
def test_mobile_audit_requires_authenticated_identity():
    response = APIClient().get("/api/v1/control-center/audit/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_mobile_audit_requires_audit_read_permission():
    user = NexoraUser.objects.create(
        email="audit-platform@example.com",
        display_name="Platform Admin",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.PLATFORM_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/audit/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_audit_filters_paginates_and_redacts_metadata():
    from django.utils import timezone

    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType

    auditor = NexoraUser.objects.create(
        email="audit-reader@example.com",
        display_name="Audit Reader",
        status=NexoraUser.Status.ACTIVE,
    )
    actor = NexoraUser.objects.create(
        email="audit-actor@example.com",
        display_name="Audit Actor",
        status=NexoraUser.Status.ACTIVE,
    )
    target = NexoraUser.objects.create(
        email="audit-target@example.com",
        display_name="Audit Target",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=auditor, role=ControlPlaneRole.AUDITOR)
    ControlPlaneAuditEvent.objects.create(
        event_type=ControlPlaneAuditEventType.PRINCIPAL_ROLE_CHANGED,
        actor=actor,
        target=target,
        success=True,
        occurred_at=timezone.now(),
        metadata={
            "role_before": "auditor",
            "role_after": "security_admin",
            "private_note": "must-not-leak",
            "api_key": "must-never-appear",
        },
    )
    ControlPlaneAuditEvent.objects.create(
        event_type=ControlPlaneAuditEventType.LOGIN_FAILED,
        actor=actor,
        success=False,
        occurred_at=timezone.now(),
        metadata={"reason": "access_denied", "error_type": "ControlPlaneAccessDenied"},
    )
    client = APIClient()
    client.force_authenticate(user=auditor)

    response = client.get(
        "/api/v1/control-center/audit/?event_type=PRINCIPAL_ROLE_CHANGED&actor=audit-actor&page=1&page_size=1"
    )
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["pagination"] == {"page": 1, "page_size": 1, "total": 1, "total_pages": 1}
    event = payload["events"][0]
    assert event["actor"]["email"] == actor.email
    assert event["target"]["email"] == target.email
    assert event["metadata_summary"] == {
        "role_before": "auditor",
        "role_after": "security_admin",
    }
    serialized = response.content.decode()
    assert "must-not-leak" not in serialized
    assert "api_key" not in serialized


@pytest.mark.django_db
def test_mobile_audit_rejects_invalid_pagination_and_filters():
    auditor = NexoraUser.objects.create(
        email="audit-validation@example.com",
        display_name="Audit Validation",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=auditor, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=auditor)

    invalid_page = client.get("/api/v1/control-center/audit/?page=0")
    oversized_page = client.get("/api/v1/control-center/audit/?page_size=500")
    invalid_event = client.get("/api/v1/control-center/audit/?event_type=UNKNOWN")
    invalid_date = client.get("/api/v1/control-center/audit/?occurred_after=not-a-date")
    assert invalid_page.status_code == 400
    assert oversized_page.status_code == 400
    assert invalid_event.status_code == 400
    assert invalid_date.status_code == 400


@pytest.mark.django_db
def test_mobile_operations_requires_services_read_permission():
    user = NexoraUser.objects.create(
        email="operations-security@example.com",
        display_name="Security Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.SECURITY_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/operations/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_operations_returns_health_and_failed_audit_alerts(monkeypatch):
    from apps.control_plane import mobile_api
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from django.utils import timezone

    operator = NexoraUser.objects.create(
        email="operations-auditor@example.com",
        display_name="Operations Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    actor = NexoraUser.objects.create(
        email="operations-actor@example.com",
        display_name="Operations Actor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.AUDITOR)
    ControlPlaneAuditEvent.objects.create(
        event_type=ControlPlaneAuditEventType.LOGIN_FAILED,
        actor=actor,
        success=False,
        occurred_at=timezone.now(),
        metadata={"reason": "access_denied"},
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    def healthy(**kwargs):
        return {
            "status": "healthy",
            "latency_ms": 2.0,
            "checked_at": kwargs["checked_at"],
            "details": {"api_route_count": 42},
        }

    monkeypatch.setattr(mobile_api, "database_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "firebase_configuration_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "api_route_diagnostic", lambda routes, **kwargs: healthy(**kwargs))
    monkeypatch.setattr(mobile_api, "route_inventory", lambda: [{"route": "/api/v1/health/"}])

    response = client.get("/api/v1/control-center/operations/")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["metrics"]["api_route_count"] == 42
    assert payload["metrics"]["failed_audit_events_24h"] == 1
    assert payload["alert_count"] == 1
    assert payload["alerts"][0]["id"] == "audit-failed-actions-24h"
    assert "operations-actor@example.com" not in response.content.decode()
    assert "metadata" not in response.content.decode()
    assert "configuration-checked only" in payload["note"]


@pytest.mark.django_db
def test_mobile_operations_emits_critical_alert_for_unavailable_database(monkeypatch):
    from apps.control_plane import mobile_api

    operator = NexoraUser.objects.create(
        email="operations-owner@example.com",
        display_name="Operations Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.OWNER)
    client = APIClient()
    client.force_authenticate(user=operator)

    def unavailable(**kwargs):
        return {
            "status": "unavailable",
            "latency_ms": None,
            "checked_at": kwargs["checked_at"],
            "details": {"error_type": "OperationalError"},
        }

    def healthy(**kwargs):
        return {
            "status": "healthy",
            "latency_ms": 1.0,
            "checked_at": kwargs["checked_at"],
            "details": {"api_route_count": 10},
        }

    monkeypatch.setattr(mobile_api, "database_diagnostic", unavailable)
    monkeypatch.setattr(mobile_api, "firebase_configuration_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "api_route_diagnostic", lambda routes, **kwargs: healthy(**kwargs))
    monkeypatch.setattr(mobile_api, "route_inventory", lambda: [{"route": "/api/v1/health/"}])

    response = client.get("/api/v1/control-center/operations/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert any(
        item["source"] == "database" and item["severity"] == "critical"
        for item in payload["alerts"]
    )
    assert "OperationalError" not in response.content.decode()


@pytest.mark.django_db
def test_mobile_integrations_requires_services_read_permission():
    user = NexoraUser.objects.create(
        email="integration-security@example.com",
        display_name="Security Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.SECURITY_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/integrations/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_integrations_reports_route_registration_and_configuration_only(monkeypatch):
    from apps.control_plane import mobile_api

    operator = NexoraUser.objects.create(
        email="integration-auditor@example.com",
        display_name="Integration Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=operator)

    monkeypatch.setattr(
        mobile_api,
        "route_inventory",
        lambda: [
            {"route": "/api/v1/identity/session/"},
            {"route": "/api/v1/quran/"},
        ],
    )
    monkeypatch.setattr(
        mobile_api,
        "firebase_configuration_diagnostic",
        lambda **kwargs: {
            "status": "healthy",
            "latency_ms": None,
            "checked_at": kwargs["checked_at"],
            "details": {"configured": True},
        },
    )

    response = client.get("/api/v1/control-center/integrations/")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["summary"]["applications_total"] >= 1
    assert payload["summary"]["applications_with_routes"] >= 1
    assert any(
        item["id"] == "firebase-auth" and item["status"] == "configured"
        for item in payload["integrations"]
    )
    assert all(item["health_check_performed"] is False for item in payload["integrations"])
    sync = payload["sync_monitoring"]
    assert sync["status"] == "discovery_only"
    assert sync["metrics_available"] is False
    assert len(sync["observed_workflows"]) == 4
    assert {item["tracking_status"] for item in sync["observed_workflows"]} == {
        "not_cross_app_sync", "asset_pipeline_only"
    }
    assert "uptime" in payload["limitations"][0].lower()


@pytest.mark.django_db
def test_mobile_jobs_monitoring_aggregates_existing_queues_without_exposing_errors():
    from datetime import timedelta
    from uuid import uuid4

    from django.utils import timezone
    from apps.dating_social_professional.models import DatingMomentMediaCleanupJob

    user = NexoraUser.objects.create(
        email="jobs-auditor@example.com",
        display_name="Jobs Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.AUDITOR)
    now = timezone.now()
    DatingMomentMediaCleanupJob.objects.create(
        source_moment_id=uuid4(),
        object_namespace="dating/moments",
        object_key="private-object-key",
        status=DatingMomentMediaCleanupJob.Status.FAILED,
        attempts=8,
        last_error="provider-secret-detail-must-not-leak",
    )
    DatingMomentMediaCleanupJob.objects.create(
        source_moment_id=uuid4(),
        object_namespace="dating/moments",
        object_key="another-private-object",
        status=DatingMomentMediaCleanupJob.Status.PROCESSING,
        attempts=2,
        locked_at=now - timedelta(minutes=30),
    )
    DatingMomentMediaCleanupJob.objects.create(
        source_moment_id=uuid4(),
        object_namespace="dating/moments",
        object_key="retry-object",
        status=DatingMomentMediaCleanupJob.Status.PENDING,
        attempts=1,
        available_at=now - timedelta(minutes=30),
    )

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.get("/api/v1/control-center/jobs/")

    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    cleanup = next(item for item in payload["queues"] if item["id"] == "dating-moment-cleanup")
    assert cleanup["counts"]["failed"] == 1
    assert cleanup["counts"]["stale_processing"] == 1
    assert cleanup["counts"]["retrying"] == 1
    assert cleanup["counts"]["overdue_pending"] == 1
    assert payload["summary"]["failed"] == 1
    assert payload["summary"]["stale_processing"] == 1
    assert payload["recent_failures"][0]["error_present"] is True
    assert "last_error" not in str(payload)
    assert "provider-secret-detail-must-not-leak" not in str(payload)
    assert "private-object-key" not in str(payload)


@pytest.mark.django_db
def test_mobile_jobs_monitoring_requires_services_read_permission():
    user = NexoraUser.objects.create(
        email="jobs-security@example.com",
        display_name="Security Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.SECURITY_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/jobs/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_operations_alert_center_includes_background_job_failures(monkeypatch):
    from uuid import uuid4

    from apps.control_plane import mobile_api
    from apps.dating_social_professional.models import DatingMomentMediaCleanupJob

    user = NexoraUser.objects.create(
        email="jobs-operations-owner@example.com",
        display_name="Operations Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.OWNER)
    DatingMomentMediaCleanupJob.objects.create(
        source_moment_id=uuid4(),
        object_namespace="dating/moments",
        object_key="failed-cleanup-object",
        status=DatingMomentMediaCleanupJob.Status.FAILED,
        attempts=8,
        last_error="internal provider error",
    )

    def healthy(**kwargs):
        return {
            "status": "healthy",
            "latency_ms": 1,
            "checked_at": kwargs["checked_at"],
            "details": {},
        }
    monkeypatch.setattr(mobile_api, "database_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "firebase_configuration_diagnostic", healthy)
    monkeypatch.setattr(mobile_api, "api_route_diagnostic", lambda routes, **kwargs: healthy(**kwargs))
    monkeypatch.setattr(mobile_api, "overall_operations_status", lambda diagnostics: "healthy")
    monkeypatch.setattr(mobile_api, "route_inventory", lambda: [])

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.get("/api/v1/control-center/operations/")

    assert response.status_code == 200
    payload = response.json()
    assert payload["metrics"]["background_jobs"]["failed"] == 1
    assert any(
        alert["source"] == "jobs" and "failed jobs" in alert["title"]
        for alert in payload["alerts"]
    )
    assert "internal provider error" not in str(payload)


@pytest.mark.django_db
def test_mobile_upload_monitoring_requires_services_read_permission():
    user = NexoraUser.objects.create(
        email="upload-security@example.com",
        display_name="Upload Security",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.SECURITY_ADMIN)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get("/api/v1/control-center/uploads/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_upload_monitoring_returns_only_sanitized_lifecycle_data(monkeypatch):
    from apps.control_plane import mobile_api

    operator = NexoraUser.objects.create(
        email="upload-auditor@example.com",
        display_name="Upload Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=operator)
    monkeypatch.setattr(
        mobile_api,
        "collect_nexverse_upload_snapshot",
        lambda: {
            "checked_at": "2026-12-09T10:00:00+00:00",
            "status": "degraded",
            "summary": {"sessions_total": 3, "created": 1, "failed": 1},
            "recent_failures": [{
                "id": "session-safe-id",
                "status": "failed",
                "asset_type": "manuscript",
                "occurred_at": "2026-12-09T09:00:00+00:00",
                "error_present": True,
                "malware_scan_status": "clean",
            }],
            "alerts": [],
            "limitations": ["Database snapshot only."],
        },
    )

    response = client.get("/api/v1/control-center/uploads/")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    payload = response.json()
    assert payload["summary"]["failed"] == 1
    assert payload["recent_failures"][0]["error_present"] is True
    serialized = response.content.decode()
    assert "storage_path" not in serialized
    assert "processing_error" not in serialized
    assert "resumable_session_uri" not in serialized


@pytest.mark.django_db
def test_mobile_upload_monitoring_reports_provider_acknowledged_progress_separately_from_processing_failures():
    from datetime import timedelta
    from django.utils import timezone
    from apps.nexverse.assets import NexverseUploadSession
    from apps.nexverse.models import NexverseAuthor, NexverseWork
    from apps.control_plane.nexverse_upload_monitoring import collect_nexverse_upload_snapshot

    operator = NexoraUser.objects.create(
        email="upload-progress-auditor@example.com",
        display_name="Upload Progress Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    author = NexverseAuthor.objects.create(
        user=operator,
        slug="upload-progress-author",
        pen_name="Upload Progress Author",
    )
    work = NexverseWork.objects.create(
        author=author,
        slug="upload-progress-work",
        title="Upload Progress Work",
    )
    common = {
        "work": work,
        "owner": operator,
        "asset_type": NexverseUploadSession.AssetType.MANUSCRIPT,
        "original_filename": "private-manuscript.pdf",
        "content_type": "application/pdf",
        "expected_size_bytes": 1024,
        "storage_path": "nexverse/private/upload-progress.pdf",
        "expires_at": timezone.now() + timedelta(minutes=10),
    }
    NexverseUploadSession.objects.create(
        **common,
        resumable_session_uri_encrypted="encrypted-provider-bearer",
        resumable_offset_bytes=512,
    )
    NexverseUploadSession.objects.create(
        **{**common, "storage_path": "nexverse/private/failed-processing.pdf"},
        status=NexverseUploadSession.Status.FAILED,
        processing_error="private-processing-error",
    )

    snapshot = collect_nexverse_upload_snapshot()

    assert snapshot["summary"]["resumable_sessions"] == 1
    assert snapshot["summary"]["transfer_in_progress"] == 1
    assert snapshot["summary"]["processing_failures"] == 1
    assert snapshot["transfer_progress"] == [{
        "id": snapshot["transfer_progress"][0]["id"],
        "asset_type": "manuscript",
        "acknowledged_bytes": 512,
        "expected_bytes": 1024,
        "progress_percent": 50.0,
        "state": "in_progress",
        "progress_source": "provider_acknowledged_offset",
    }]
    serialized = str(snapshot)
    assert "encrypted-provider-bearer" not in serialized
    assert "private-manuscript.pdf" not in serialized
    assert "private-processing-error" not in serialized


@pytest.mark.django_db
def test_mobile_upload_reconciliation_requires_operations_manage():
    user = NexoraUser.objects.create(
        email="upload-auditor@example.com",
        display_name="Upload Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=user, role=ControlPlaneRole.AUDITOR)
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/control-center/uploads/00000000-0000-0000-0000-000000000001/reconcile/",
        {},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_mobile_upload_reconciliation_updates_provider_offset_and_audits_action(monkeypatch):
    from types import SimpleNamespace
    from datetime import timedelta
    from django.utils import timezone
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from apps.control_plane import mobile_api
    from apps.nexverse.assets import NexverseUploadSession
    from apps.nexverse.models import NexverseAuthor, NexverseWork
    from infrastructure.firebase.providers.resumable_storage import ProviderUploadState

    operator = NexoraUser.objects.create(
        email="upload-operator@example.com",
        display_name="Upload Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.OWNER)
    author = NexverseAuthor.objects.create(
        user=operator,
        slug="upload-operator-author",
        pen_name="Upload Operator",
    )
    work = NexverseWork.objects.create(
        author=author,
        slug="upload-operator-work",
        title="Upload Operator Work",
    )
    session = NexverseUploadSession.objects.create(
        work=work,
        owner=operator,
        asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
        original_filename="private.pdf",
        content_type="application/pdf",
        expected_size_bytes=2048,
        storage_path="nexverse/private/reconcile.pdf",
        expires_at=timezone.now() + timedelta(minutes=10),
        resumable_session_uri_encrypted="encrypted-provider-session",
        resumable_offset_bytes=512,
    )
    provider_state = ProviderUploadState(
        acknowledged_offset_bytes=1536,
        complete=False,
    )
    provider_calls = {"count": 0}
    def get_status(*args, **kwargs):
        provider_calls["count"] += 1
        return provider_state
    transport = SimpleNamespace(get_status=get_status)
    monkeypatch.setattr(
        mobile_api,
        "FirebaseProviderRegistry",
        lambda: SimpleNamespace(storage=lambda: SimpleNamespace(bucket=object())),
    )
    monkeypatch.setattr(
        mobile_api,
        "GoogleCloudResumableUploadTransport",
        lambda bucket: transport,
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    url = f"/api/v1/control-center/uploads/{session.pk}/reconcile/"
    missing_key = client.post(url, {}, format="json")
    assert missing_key.status_code == 400

    headers = {"HTTP_IDEMPOTENCY_KEY": "upload-reconcile-success-0001"}
    invalid_payload = client.post(url, {"unexpected": True}, format="json", **headers)
    assert invalid_payload.status_code == 400
    response = client.post(url, {}, format="json", **headers)

    assert response.status_code == 200
    assert response.json()["acknowledged_bytes"] == 1536
    assert response.json()["complete"] is False
    assert response.json()["asset_status"] == NexverseUploadSession.Status.CREATED
    replay = client.post(url, {}, format="json", **headers)
    assert replay.status_code == 200
    assert replay["Idempotency-Replayed"] == "true"
    assert replay.json() == response.json()
    assert provider_calls["count"] == 1

    session.status = NexverseUploadSession.Status.FAILED
    session.save(update_fields=("status", "updated_at"))
    replay_after_lifecycle_change = client.post(url, {}, format="json", **headers)
    assert replay_after_lifecycle_change.status_code == 200
    assert replay_after_lifecycle_change["Idempotency-Replayed"] == "true"
    session.status = NexverseUploadSession.Status.CREATED
    session.save(update_fields=("status", "updated_at"))

    other_session = NexverseUploadSession.objects.create(
        work=work,
        owner=operator,
        asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
        original_filename="another-private.pdf",
        content_type="application/pdf",
        expected_size_bytes=2048,
        storage_path="nexverse/private/another-reconcile.pdf",
        expires_at=timezone.now() + timedelta(minutes=10),
        resumable_session_uri_encrypted="encrypted-another-provider-session",
    )
    conflict = client.post(
        f"/api/v1/control-center/uploads/{other_session.pk}/reconcile/",
        {},
        format="json",
        **headers,
    )
    assert conflict.status_code == 409
    assert provider_calls["count"] == 1
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT
    ).count() == 1

    history = client.get("/api/v1/control-center/uploads/")
    assert history.status_code == 200
    history_payload = history.json()
    assert history_payload["actions"]["can_view_action_history"] is True
    assert len(history_payload["operator_actions"]) == 1
    assert history_payload["operator_actions"][0]["actor_email"] == operator.email
    assert "idempotency_key_hash" not in str(history_payload)

    audit = client.get(
        "/api/v1/control-center/audit/",
        {"event_type": ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_RECONCILED},
    )
    assert audit.status_code == 200
    audit_metadata = audit.json()["events"][0]["metadata_summary"]
    assert audit_metadata["action_type"] == "nexverse_upload_reconcile"
    assert audit_metadata["session_id"] == str(session.pk)
    assert audit_metadata["acknowledged_bytes"] == 1536
    assert "idempotency_key_hash" not in str(audit.json())

    session.refresh_from_db()
    assert session.resumable_offset_bytes == 1536
    assert session.status == NexverseUploadSession.Status.CREATED
    event = ControlPlaneAuditEvent.objects.get(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_RECONCILED
    )
    assert event.actor_id == operator.pk
    assert event.target_id == operator.pk
    assert event.metadata["session_id"] == str(session.pk)
    assert "encrypted-provider-session" not in response.content.decode()


@pytest.mark.django_db
def test_mobile_upload_snapshot_includes_sanitized_transfer_incidents():
    from apps.control_plane.audit import ControlPlaneAuditEventType, record_control_plane_audit

    operator = NexoraUser.objects.create(
        email="upload-incident-owner@example.com",
        display_name="Upload Incident Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.OWNER)
    record_control_plane_audit(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
        actor=operator,
        target=operator,
        success=False,
        metadata={
            "session_id": "00000000-0000-0000-0000-000000000123",
            "failure_stage": "chunk_transfer",
            "error_type": "ResumableUploadProviderError",
        },
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.get("/api/v1/control-center/uploads/")

    assert response.status_code == 200
    payload = response.json()
    assert payload["transfer_incidents"][0]["failure_stage"] == "chunk_transfer"
    assert payload["transfer_incidents"][0]["error_type"] == "ResumableUploadProviderError"
    assert payload["actions"]["can_reconcile"] is True
    assert payload["actions"]["can_view_action_history"] is True
    assert payload["operator_actions"] == []


@pytest.mark.django_db
def test_mobile_upload_operator_history_requires_audit_read():
    from uuid import uuid4
    from apps.control_plane.models import ControlPlaneOperatorAction

    operator = NexoraUser.objects.create(
        email="upload-platform-operator@example.com",
        display_name="Upload Platform Operator",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.PLATFORM_ADMIN)
    ControlPlaneOperatorAction.objects.create(
        actor=operator,
        idempotency_key_hash="a" * 64,
        request_fingerprint="b" * 64,
        action_type="nexverse_upload_reconcile",
        target_session_id=uuid4(),
        status=ControlPlaneOperatorAction.Status.COMPLETED,
        response_status=200,
        response_payload={"detail": "safe receipt"},
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.get("/api/v1/control-center/uploads/")

    assert response.status_code == 200
    payload = response.json()
    assert payload["actions"]["can_view_action_history"] is False
    assert payload["operator_actions"] == []


@pytest.mark.django_db
def test_mobile_upload_reconciliation_failure_is_audited_without_provider_details(monkeypatch):
    from types import SimpleNamespace
    from datetime import timedelta
    from django.utils import timezone
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from apps.control_plane import mobile_api
    from apps.nexverse.assets import NexverseUploadSession
    from apps.nexverse.models import NexverseAuthor, NexverseWork
    from infrastructure.firebase.providers.resumable_storage import ResumableUploadProviderError

    operator = NexoraUser.objects.create(
        email="upload-reconcile-failure@example.com",
        display_name="Upload Reconcile Failure",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=operator, role=ControlPlaneRole.OWNER)
    author = NexverseAuthor.objects.create(
        user=operator,
        slug="upload-reconcile-failure-author",
        pen_name="Upload Reconcile Failure",
    )
    work = NexverseWork.objects.create(
        author=author,
        slug="upload-reconcile-failure-work",
        title="Upload Reconcile Failure Work",
    )
    session = NexverseUploadSession.objects.create(
        work=work,
        owner=operator,
        asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
        original_filename="private.pdf",
        content_type="application/pdf",
        expected_size_bytes=2048,
        storage_path="nexverse/private/reconcile-failure.pdf",
        expires_at=timezone.now() + timedelta(minutes=10),
        resumable_session_uri_encrypted="encrypted-provider-session",
    )
    provider_calls = {"count": 0}
    def get_status(*args, **kwargs):
        provider_calls["count"] += 1
        raise ResumableUploadProviderError("provider body must not be stored")
    transport = SimpleNamespace(get_status=get_status)
    monkeypatch.setattr(
        mobile_api,
        "FirebaseProviderRegistry",
        lambda: SimpleNamespace(storage=lambda: SimpleNamespace(bucket=object())),
    )
    monkeypatch.setattr(
        mobile_api,
        "GoogleCloudResumableUploadTransport",
        lambda bucket: transport,
    )
    client = APIClient()
    client.force_authenticate(user=operator)

    response = client.post(
        f"/api/v1/control-center/uploads/{session.pk}/reconcile/",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="upload-reconcile-failure-0001",
    )

    assert response.status_code == 502
    replay = client.post(
        f"/api/v1/control-center/uploads/{session.pk}/reconcile/",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="upload-reconcile-failure-0001",
    )
    assert replay.status_code == 502
    assert replay["Idempotency-Replayed"] == "true"
    assert replay.json() == response.json()
    assert provider_calls["count"] == 1
    event = ControlPlaneAuditEvent.objects.get(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED
    )
    assert event.metadata["failure_stage"] == "operator_reconcile"
    assert event.metadata["error_type"] == "ResumableUploadProviderError"
    assert "provider body" not in str(event.metadata)
    assert "encrypted-provider-session" not in response.content.decode()
    session.refresh_from_db()
    assert session.resumable_offset_bytes == 0
    assert session.status == NexverseUploadSession.Status.CREATED



@pytest.mark.django_db
def test_security_incident_triage_creates_deduplicated_case_from_active_signal(monkeypatch):
    from apps.control_plane import mobile_api
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType

    owner = NexoraUser.objects.create(
        email="incident-owner@example.com",
        display_name="Incident Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    monkeypatch.setattr(mobile_api, "collect_operator_action_monitoring_snapshot", lambda: {
        "alerts": [{
            "id": "operator-idempotency-conflicts-24h",
            "severity": "warning",
            "title": "Konflik idempotensi berulang",
            "count": 3,
            "message": "Tinjau konteks aktivitas.",
        }]
    })
    client = APIClient()
    client.force_authenticate(user=owner)

    first = client.post(
        "/api/v1/control-center/incidents/",
        {"alert_id": "operator-idempotency-conflicts-24h"},
        format="json",
    )
    second = client.post(
        "/api/v1/control-center/incidents/",
        {"alert_id": "operator-idempotency-conflicts-24h"},
        format="json",
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["incident"]["id"] == second.json()["incident"]["id"]
    assert first.json()["incident"]["acknowledgement_due_at"] is not None
    assert first.json()["incident"]["resolution_due_at"] is not None
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_CREATED
    ).count() == 1


@pytest.mark.django_db
def test_security_incident_triage_requires_permission_and_audits_transitions():
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from apps.control_plane.security_incidents import ControlPlaneSecurityIncident

    owner = NexoraUser.objects.create(
        email="incident-triage-owner@example.com",
        display_name="Incident Triage Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    auditor = NexoraUser.objects.create(
        email="incident-triage-auditor@example.com",
        display_name="Incident Triage Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=auditor, role=ControlPlaneRole.AUDITOR)
    incident = ControlPlaneSecurityIncident.objects.create(
        alert_id="operator-idempotency-conflicts-24h",
        source_key="operator-idempotency-conflicts-24h:20261209",
        source="operator_action_anomaly",
        severity="warning",
        title="Repeated conflicts",
        summary="Triage this signal.",
        created_by=owner,
    )
    auditor_client = APIClient()
    auditor_client.force_authenticate(user=auditor)
    denied = auditor_client.patch(
        f"/api/v1/control-center/incidents/{incident.pk}/",
        {"status": "acknowledged"},
        format="json",
    )
    assert denied.status_code == 403

    client = APIClient()
    client.force_authenticate(user=owner)
    acknowledged = client.patch(
        f"/api/v1/control-center/incidents/{incident.pk}/",
        {"status": "acknowledged", "note": "Reviewed initial signal."},
        format="json",
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["incident"]["status"] == "acknowledged"
    invalid = client.patch(
        f"/api/v1/control-center/incidents/{incident.pk}/",
        {"status": "open"},
        format="json",
    )
    assert invalid.status_code == 409
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_UPDATED
    ).count() == 1


@pytest.mark.django_db
def test_security_incident_escalation_is_sla_driven_idempotent_and_audited():
    from datetime import timedelta

    from django.utils import timezone
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from apps.control_plane.incident_escalation import process_due_security_incident_escalations
    from apps.control_plane.security_incidents import (
        ControlPlaneIncidentNotification,
        ControlPlaneSecurityIncident,
    )

    owner = NexoraUser.objects.create(
        email="incident-escalation-owner@example.com",
        display_name="Escalation Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    now = timezone.now()
    incident = ControlPlaneSecurityIncident.objects.create(
        alert_id="operator-reconciliation-failures-1h",
        source_key="escalation-test-unique",
        source="operator_action_anomaly",
        severity=ControlPlaneSecurityIncident.Severity.CRITICAL,
        title="Critical incident",
        summary="Test SLA escalation.",
        created_by=owner,
        acknowledgement_due_at=now - timedelta(minutes=1),
        resolution_due_at=now + timedelta(minutes=30),
    )

    assert process_due_security_incident_escalations(now=now) == 1
    incident.refresh_from_db()
    assert incident.escalation_level == 1
    assert ControlPlaneIncidentNotification.objects.filter(incident=incident, level=1).count() == 1
    assert process_due_security_incident_escalations(now=now) == 0
    assert ControlPlaneIncidentNotification.objects.filter(incident=incident, level=1).count() == 1

    incident.resolution_due_at = now - timedelta(minutes=1)
    incident.save(update_fields=["resolution_due_at"])
    assert process_due_security_incident_escalations(now=now) == 1
    incident.refresh_from_db()
    assert incident.escalation_level == 2
    assert ControlPlaneIncidentNotification.objects.filter(incident=incident).count() == 2
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_ESCALATED
    ).count() == 2


@pytest.mark.django_db
def test_security_incident_notification_inbox_is_recipient_scoped_and_audited():
    from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType
    from apps.control_plane.security_incidents import ControlPlaneIncidentNotification, ControlPlaneSecurityIncident

    owner = NexoraUser.objects.create(
        email="incident-notification-owner@example.com",
        display_name="Notification Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    auditor = NexoraUser.objects.create(
        email="incident-notification-auditor@example.com",
        display_name="Notification Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=auditor, role=ControlPlaneRole.AUDITOR)
    incident = ControlPlaneSecurityIncident.objects.create(
        alert_id="operator-idempotency-conflicts-24h",
        source_key="notification-test-unique",
        source="operator_action_anomaly",
        severity="warning",
        title="Repeated conflicts",
        summary="Notification access test.",
        created_by=owner,
    )
    notification = ControlPlaneIncidentNotification.objects.create(
        incident=incident,
        recipient=owner,
        level=1,
        title="Respons awal terlambat",
        body="Tinjau insiden.",
    )

    auditor_client = APIClient()
    auditor_client.force_authenticate(user=auditor)
    denied = auditor_client.post(
        f"/api/v1/control-center/incident-notifications/{notification.pk}/read/",
        {},
        format="json",
    )
    assert denied.status_code == 403

    client = APIClient()
    client.force_authenticate(user=owner)
    response = client.post(
        f"/api/v1/control-center/incident-notifications/{notification.pk}/read/",
        {},
        format="json",
    )
    assert response.status_code == 200
    notification.refresh_from_db()
    assert notification.read_at is not None
    assert ControlPlaneAuditEvent.objects.filter(
        event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_NOTIFICATION_READ
    ).count() == 1
    audit = client.get("/api/v1/control-center/audit/")
    assert audit.status_code == 200
    read_event = next(
        item for item in audit.json()["events"]
        if item["event_type"] == ControlPlaneAuditEventType.SECURITY_INCIDENT_NOTIFICATION_READ
    )
    assert read_event["metadata_summary"]["notification_id"] == str(notification.pk)
    assert read_event["metadata_summary"]["incident_id"] == str(incident.pk)
    assert read_event["metadata_summary"]["level"] == 1

@pytest.mark.django_db
def test_security_incident_assignment_is_limited_to_authorized_active_operators():
    from apps.control_plane.security_incidents import ControlPlaneSecurityIncident

    owner = NexoraUser.objects.create(
        email="incident-assignment-owner@example.com",
        display_name="Assignment Owner",
        status=NexoraUser.Status.ACTIVE,
    )
    manager = NexoraUser.objects.create(
        email="incident-assignment-manager@example.com",
        display_name="Assignment Manager",
        status=NexoraUser.Status.ACTIVE,
    )
    auditor = NexoraUser.objects.create(
        email="incident-assignment-auditor@example.com",
        display_name="Assignment Auditor",
        status=NexoraUser.Status.ACTIVE,
    )
    ControlPlanePrincipal.objects.create(user=owner, role=ControlPlaneRole.OWNER)
    ControlPlanePrincipal.objects.create(user=manager, role=ControlPlaneRole.SECURITY_ADMIN)
    ControlPlanePrincipal.objects.create(user=auditor, role=ControlPlaneRole.AUDITOR)
    incident = ControlPlaneSecurityIncident.objects.create(
        alert_id="assignment-test",
        source_key="assignment-test-unique",
        source="operator_action_anomaly",
        severity="warning",
        title="Assignment test",
        summary="Verify assignee permission boundary.",
        created_by=owner,
    )

    client = APIClient()
    client.force_authenticate(user=owner)
    snapshot = client.get("/api/v1/control-center/incidents/")
    assert snapshot.status_code == 200
    assert {item["user_id"] for item in snapshot.json()["assignable_operators"]} == {
        str(owner.pk), str(manager.pk)
    }

    denied = client.patch(
        f"/api/v1/control-center/incidents/{incident.pk}/",
        {"assigned_to_user_id": str(auditor.pk)},
        format="json",
    )
    assert denied.status_code == 400

    assigned = client.patch(
        f"/api/v1/control-center/incidents/{incident.pk}/",
        {"assigned_to_user_id": str(manager.pk)},
        format="json",
    )
    assert assigned.status_code == 200
    assert assigned.json()["incident"]["assigned_to"]["user_id"] == str(manager.pk)

