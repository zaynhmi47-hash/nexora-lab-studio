from __future__ import annotations

from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .diagnostics import (
    api_route_diagnostic,
    database_diagnostic,
    firebase_configuration_diagnostic,
    overall_operations_status,
    route_inventory,
)
from .models import ControlPlanePermission, ControlPlanePrincipal, ControlPlaneRole
from .registry import application_snapshot
from .services import ControlPlaneRoleManagementError, manage_control_plane_principal
from apps.identity.models import IdentityDevice, IdentityLoginEvent


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileOverviewView(APIView):
    """Authenticated mobile overview for explicitly authorized Office operators."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(user_id=request.user.pk, enabled=True, deleted_at__isnull=True)
            .first()
        )
        if principal is None:
            return Response(
                {"detail": "An enabled Nexora Office operator account is required."},
                status=403,
            )
        if not principal.has_permission(ControlPlanePermission.DASHBOARD_READ):
            return Response(
                {"detail": "Control Center dashboard permission is required."},
                status=403,
            )

        checked_at = timezone.now().isoformat()
        database = database_diagnostic(checked_at=checked_at)
        firebase = firebase_configuration_diagnostic(checked_at=checked_at)
        try:
            routes = route_inventory()
            api = api_route_diagnostic(routes, checked_at=checked_at)
            applications = application_snapshot(routes)
        except Exception as exc:
            routes = []
            api = {
                "status": "unavailable",
                "latency_ms": None,
                "checked_at": checked_at,
                "details": {"error_type": exc.__class__.__name__},
            }
            applications = []

        diagnostics = {
            "database": database,
            "firebase": firebase,
            "api": api,
        }
        return Response({
            "status": overall_operations_status(diagnostics),
            "checked_at": checked_at,
            "operator": {
                "user_id": str(principal.user_id),
                "email": principal.user.email,
                "role": principal.role,
            },
            "diagnostics": {
                name: {
                    "status": item["status"],
                    "latency_ms": item["latency_ms"],
                    "checked_at": item["checked_at"],
                }
                for name, item in diagnostics.items()
            },
            "applications": [
                {
                    "id": app["id"],
                    "name": app["name"],
                    "kind": app["kind"],
                    "description": app["description"],
                    "status": app["status"],
                    "route_count": app["route_count"],
                }
                for app in applications
            ],
        })



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobilePrincipalsView(APIView):
    """Owner-only operator inventory and role/status management for Office mobile."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _actor(user):
        return (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(user_id=user.pk, enabled=True, deleted_at__isnull=True)
            .first()
        )

    @staticmethod
    def _serialize(principal):
        return {
            "user_id": str(principal.user_id),
            "email": principal.user.email,
            "role": principal.role,
            "enabled": principal.enabled,
            "last_authenticated_at": (
                principal.last_authenticated_at.isoformat()
                if principal.last_authenticated_at else None
            ),
        }

    def get(self, request):
        actor = self._actor(request.user)
        if actor is None:
            return Response({"detail": "An enabled Nexora Office operator account is required."}, status=403)
        if actor.role != ControlPlaneRole.OWNER:
            return Response({"detail": "Owner permission is required to manage operators."}, status=403)

        principals = (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(deleted_at__isnull=True)
            .order_by("user__email")
        )
        return Response({
            "principals": [self._serialize(item) for item in principals],
            "roles": [{"value": value, "label": label} for value, label in ControlPlaneRole.choices],
        })

    def patch(self, request):
        actor = self._actor(request.user)
        if actor is None:
            return Response({"detail": "An enabled Nexora Office operator account is required."}, status=403)
        if actor.role != ControlPlaneRole.OWNER:
            return Response({"detail": "Owner permission is required to manage operators."}, status=403)

        payload = request.data
        if not isinstance(payload, dict):
            return Response({"detail": "Request body must be a JSON object."}, status=400)
        allowed = {"user_id", "role", "enabled"}
        if set(payload) - allowed:
            return Response({"detail": "Unsupported operator fields were supplied."}, status=400)
        target_user_id = payload.get("user_id")
        if not isinstance(target_user_id, str) or not target_user_id.strip():
            return Response({"detail": "user_id is required."}, status=400)
        if "role" not in payload and "enabled" not in payload:
            return Response({"detail": "At least one of role or enabled is required."}, status=400)
        role = payload.get("role")
        enabled = payload.get("enabled")
        if role is not None and not isinstance(role, str):
            return Response({"detail": "role must be a string."}, status=400)
        if enabled is not None and not isinstance(enabled, bool):
            return Response({"detail": "enabled must be a boolean."}, status=400)

        try:
            target = manage_control_plane_principal(
                actor=actor,
                target_user_id=target_user_id.strip(),
                role=role,
                enabled=enabled,
            )
        except ControlPlaneRoleManagementError as exc:
            return Response({"detail": str(exc)}, status=400)
        except Exception:
            return Response({"detail": "Operator management request could not be completed."}, status=500)
        return Response(self._serialize(target))



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileSecurityView(APIView):
    """Read-only security overview for Control Center roles with security.read.

    This view intentionally consumes the canonical Identity device and login-event
    records and never returns raw provider claims or device fingerprint material.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(user_id=request.user.pk, enabled=True, deleted_at__isnull=True)
            .first()
        )
        if principal is None or not principal.has_permission(ControlPlanePermission.SECURITY_READ):
            return Response({"detail": "Security Center permission is required."}, status=403)

        try:
            limit = min(100, max(1, int(request.query_params.get("limit", "30"))))
        except (TypeError, ValueError):
            return Response({"detail": "limit must be an integer."}, status=400)

        events = (
            IdentityLoginEvent.objects.filter(deleted_at__isnull=True)
            .select_related("user", "device")
            .order_by("-occurred_at")[:limit]
        )
        devices = (
            IdentityDevice.objects.filter(deleted_at__isnull=True)
            .select_related("user")
            .order_by("-last_seen_at")[:100]
        )
        active_devices = IdentityDevice.objects.filter(
            deleted_at__isnull=True, revoked_at__isnull=True
        ).count()
        revoked_devices = IdentityDevice.objects.filter(
            deleted_at__isnull=True, revoked_at__isnull=False
        ).count()

        return Response({
            "checked_at": timezone.now().isoformat(),
            "summary": {
                "login_events_returned": len(events),
                "active_devices": active_devices,
                "revoked_devices": revoked_devices,
            },
            "events": [{
                "event_type": event.event_type,
                "occurred_at": event.occurred_at.isoformat(),
                "user_id": str(event.user_id),
                "email": event.user.email,
                "device": {
                    "display_name": event.device.display_name,
                    "platform": event.device.platform,
                } if event.device else None,
            } for event in events],
            "devices": [{
                "id": str(device.id),
                "user_id": str(device.user_id),
                "email": device.user.email,
                "display_name": device.display_name,
                "platform": device.platform,
                "first_seen_at": device.first_seen_at.isoformat(),
                "last_seen_at": device.last_seen_at.isoformat(),
                "trusted_at": device.trusted_at.isoformat() if device.trusted_at else None,
                "revoked_at": device.revoked_at.isoformat() if device.revoked_at else None,
            } for device in devices],
        })
