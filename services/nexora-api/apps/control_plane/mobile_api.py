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
from .models import ControlPlanePermission, ControlPlanePrincipal
from .registry import application_snapshot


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
