from __future__ import annotations

import hashlib
import re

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
from .models import ControlPlaneOperatorAction, ControlPlanePermission, ControlPlanePrincipal, ControlPlaneRole
from .registry import application_snapshot
from .services import ControlPlaneRoleManagementError, manage_control_plane_principal
from apps.identity.models import IdentityDevice, IdentityLoginEvent
from .job_monitoring import collect_job_monitoring_snapshot
from .worker_monitoring import collect_worker_execution_snapshot
from .schedule_monitoring import collect_schedule_reliability_snapshot
from .sync_discovery import collect_sync_workflow_discovery_snapshot
from .nexverse_upload_monitoring import collect_nexverse_upload_snapshot
from .operator_action_monitoring import collect_operator_action_monitoring_snapshot
from .audit import ControlPlaneAuditEventType, record_control_plane_audit
from apps.nexverse.assets import NexverseUploadSession
from infrastructure.firebase.registry import FirebaseProviderRegistry
from infrastructure.firebase.providers.resumable_storage import (
    GoogleCloudResumableUploadTransport,
)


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



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileAuditView(APIView):
    """Paginated, permission-gated audit explorer with a strict metadata allowlist."""

    permission_classes = [IsAuthenticated]
    SAFE_METADATA_KEYS = frozenset({
        "role", "role_before", "role_after", "enabled_before", "enabled_after",
        "reason", "error_type", "action_id", "session_id", "action_type",
        "failure_stage", "reason_code", "acknowledged_bytes", "expected_bytes",
        "provider_complete", "incident_id", "alert_id", "severity", "status_before",
        "status_after", "changed_fields", "escalation_level", "due_type",
        "notification_recipient_count", "notification_id", "level",
    })

    @staticmethod
    def _parse_timestamp(value, name):
        from django.utils.dateparse import parse_datetime
        from django.utils.timezone import is_aware

        parsed = parse_datetime(value)
        if parsed is None or not is_aware(parsed):
            raise ValueError(f"{name} must be an ISO-8601 timestamp with timezone.")
        return parsed

    @classmethod
    def _metadata_summary(cls, metadata):
        if not isinstance(metadata, dict):
            return {}
        summary = {}
        valid_roles = set(ControlPlaneRole.values)
        valid_reasons = {
            "bootstrap_locked", "existing_principal", "access_denied",
            "authentication_error",
        }
        valid_recovery_reasons = {
            "idempotency_key_reused_for_different_request",
        }
        valid_failure_stages = {
            "resumable_start", "status_reconciliation", "chunk_transfer",
            "operator_reconcile",
        }
        valid_incident_alerts = {
            "operator-idempotency-conflicts-24h",
            "operator-reconciliation-failures-1h",
            "operator-action-burst-1h",
        }
        valid_incident_statuses = {"open", "acknowledged", "investigating", "resolved", "false_positive"}
        valid_incident_changes = {"status", "assignment", "note_added", "resolution_code"}
        for key in cls.SAFE_METADATA_KEYS:
            if key not in metadata:
                continue
            value = metadata[key]
            if key in {"role", "role_before", "role_after"}:
                if isinstance(value, str) and value in valid_roles:
                    summary[key] = value
            elif key in {"enabled_before", "enabled_after"}:
                if isinstance(value, bool):
                    summary[key] = value
            elif key == "reason":
                if isinstance(value, str) and value in valid_reasons:
                    summary[key] = value
            elif key == "error_type":
                if isinstance(value, str) and value.isidentifier() and len(value) <= 64:
                    summary[key] = value
            elif key in {"action_id", "session_id"}:
                from uuid import UUID
                if not isinstance(value, str):
                    continue
                try:
                    summary[key] = str(UUID(value))
                except (TypeError, ValueError, AttributeError):
                    continue
            elif key == "action_type":
                if value == "nexverse_upload_reconcile":
                    summary[key] = value
            elif key == "failure_stage":
                if isinstance(value, str) and value in valid_failure_stages:
                    summary[key] = value
            elif key == "reason_code":
                if isinstance(value, str) and value in valid_recovery_reasons:
                    summary[key] = value
            elif key in {"acknowledged_bytes", "expected_bytes"}:
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    summary[key] = value
            elif key == "provider_complete":
                if isinstance(value, bool):
                    summary[key] = value
            elif key in {"incident_id", "notification_id"}:
                from uuid import UUID
                if isinstance(value, str):
                    try:
                        summary[key] = str(UUID(value))
                    except (TypeError, ValueError, AttributeError):
                        continue
            elif key == "alert_id":
                if isinstance(value, str) and value in valid_incident_alerts:
                    summary[key] = value
            elif key == "severity":
                if isinstance(value, str) and value in {"critical", "warning", "info"}:
                    summary[key] = value
            elif key in {"status_before", "status_after"}:
                if isinstance(value, str) and value in valid_incident_statuses:
                    summary[key] = value
            elif key == "changed_fields":
                if isinstance(value, list) and len(value) <= 4 and all(
                    isinstance(item, str) and item in valid_incident_changes for item in value
                ):
                    summary[key] = value
            elif key in {"escalation_level", "level"}:
                if isinstance(value, int) and not isinstance(value, bool) and value in {1, 2}:
                    summary[key] = value
            elif key == "due_type":
                if value in {"acknowledgement", "resolution"}:
                    summary[key] = value
            elif key == "notification_recipient_count":
                if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
                    summary[key] = value
        return summary

    def get(self, request):
        from apps.control_plane.audit import ControlPlaneAuditEvent, ControlPlaneAuditEventType

        principal = (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(user_id=request.user.pk, enabled=True, deleted_at__isnull=True)
            .first()
        )
        if principal is None or not principal.has_permission(ControlPlanePermission.AUDIT_READ):
            return Response({"detail": "Audit Explorer permission is required."}, status=403)

        try:
            page = int(request.query_params.get("page", "1"))
            page_size = int(request.query_params.get("page_size", "25"))
        except (TypeError, ValueError):
            return Response({"detail": "page and page_size must be integers."}, status=400)
        if page < 1 or page_size < 1 or page_size > 50:
            return Response({"detail": "page must be positive and page_size must be between 1 and 50."}, status=400)

        event_type = request.query_params.get("event_type", "").strip()
        success = request.query_params.get("success", "").strip().lower()
        actor_email = request.query_params.get("actor", "").strip()
        target_email = request.query_params.get("target", "").strip()
        if len(actor_email) > 254 or len(target_email) > 254:
            return Response({"detail": "actor and target filters must not exceed 254 characters."}, status=400)
        if event_type and event_type not in set(ControlPlaneAuditEventType.values):
            return Response({"detail": "Unknown audit event type."}, status=400)
        if success and success not in {"true", "false"}:
            return Response({"detail": "success must be true or false."}, status=400)

        try:
            after = self._parse_timestamp(request.query_params["occurred_after"], "occurred_after") if request.query_params.get("occurred_after") else None
            before = self._parse_timestamp(request.query_params["occurred_before"], "occurred_before") if request.query_params.get("occurred_before") else None
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        if after and before and after >= before:
            return Response({"detail": "occurred_after must be earlier than occurred_before."}, status=400)

        queryset = ControlPlaneAuditEvent.objects.select_related("actor", "target")
        if event_type:
            queryset = queryset.filter(event_type=event_type)
        if success:
            queryset = queryset.filter(success=(success == "true"))
        if actor_email:
            queryset = queryset.filter(actor__email__icontains=actor_email)
        if target_email:
            queryset = queryset.filter(target__email__icontains=target_email)
        if after:
            queryset = queryset.filter(occurred_at__gte=after)
        if before:
            queryset = queryset.filter(occurred_at__lt=before)

        total = queryset.count()
        start = (page - 1) * page_size
        events = queryset.order_by("-occurred_at", "-id")[start:start + page_size]
        return Response({
            "events": [{
                "id": str(event.id),
                "event_type": event.event_type,
                "success": event.success,
                "occurred_at": event.occurred_at.isoformat(),
                "actor": {"user_id": str(event.actor_id), "email": event.actor.email} if event.actor else None,
                "target": {"user_id": str(event.target_id), "email": event.target.email} if event.target else None,
                "metadata_summary": self._metadata_summary(event.metadata),
            } for event in events],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size,
            },
            "event_types": [{"value": value, "label": label} for value, label in ControlPlaneAuditEventType.choices],
        })


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileOperationsView(APIView):
    """Read-only operational snapshot and derived alerts for Office mobile."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = (
            ControlPlanePrincipal.objects.select_related("user")
            .filter(user_id=request.user.pk, enabled=True, deleted_at__isnull=True)
            .first()
        )
        if principal is None or not principal.has_permission(ControlPlanePermission.SERVICES_READ):
            return Response({"detail": "Operations monitoring permission is required."}, status=403)

        checked_at = timezone.now()
        timestamp = checked_at.isoformat()
        diagnostics = {}
        try:
            diagnostics["database"] = database_diagnostic(checked_at=timestamp)
        except Exception as exc:
            diagnostics["database"] = {
                "status": "unavailable", "latency_ms": None, "checked_at": timestamp,
                "details": {"error_type": exc.__class__.__name__},
            }
        try:
            diagnostics["firebase"] = firebase_configuration_diagnostic(checked_at=timestamp)
        except Exception as exc:
            diagnostics["firebase"] = {
                "status": "unavailable", "latency_ms": None, "checked_at": timestamp,
                "details": {"error_type": exc.__class__.__name__},
            }
        try:
            routes = route_inventory()
            diagnostics["api"] = api_route_diagnostic(routes, checked_at=timestamp)
        except Exception as exc:
            diagnostics["api"] = {
                "status": "unavailable", "latency_ms": None, "checked_at": timestamp,
                "details": {"error_type": exc.__class__.__name__},
            }

        alerts = []
        for service_name, label in (
            ("database", "Database"),
            ("firebase", "Firebase configuration"),
            ("api", "API route inventory"),
        ):
            diagnostic = diagnostics[service_name]
            if diagnostic["status"] != "healthy":
                alerts.append({
                    "id": f"service-{service_name}",
                    "severity": "critical" if diagnostic["status"] == "unavailable" else "warning",
                    "source": service_name,
                    "title": f"{label} {diagnostic['status']}",
                    "message": (
                        f"{label} check returned {diagnostic['status']}. "
                        "Inspect the service configuration and deployment logs."
                    ),
                    "occurred_at": diagnostic["checked_at"],
                })

        from datetime import timedelta
        from apps.control_plane.audit import ControlPlaneAuditEvent

        try:
            job_snapshot = collect_job_monitoring_snapshot(checked_at=checked_at)
            job_metrics = job_snapshot["summary"]
            alerts.extend(job_snapshot["alerts"])
        except Exception:
            job_snapshot = None
            job_metrics = None
            alerts.append({
                "id": "background-job-metrics-unavailable",
                "severity": "warning",
                "source": "jobs",
                "title": "Background job metrics unavailable",
                "message": "The registered background job queues could not be read; verify database and queue model availability.",
                "occurred_at": timestamp,
            })

        try:
            schedule_snapshot = collect_schedule_reliability_snapshot(checked_at=checked_at)
            schedule_metrics = schedule_snapshot["summary"]
            for schedule in schedule_snapshot["schedules"]:
                if schedule["status"] in {"overdue", "failed", "invalid_config"}:
                    alerts.append({
                        "id": f"schedule-{schedule['id']}-{schedule['status']}",
                        "severity": "warning",
                        "source": "scheduler",
                        "title": f"{schedule['name']}: {schedule['status'].replace('_', ' ')}",
                        "message": (
                            f"{schedule['name']} is {schedule['status'].replace('_', ' ')}. "
                            "Verify the deployment schedule and its interval configuration."
                        ),
                        "occurred_at": schedule["last_started_at"] or timestamp,
                    })
        except Exception:
            schedule_snapshot = None
            schedule_metrics = None
            alerts.append({
                "id": "scheduler-metrics-unavailable",
                "severity": "warning",
                "source": "scheduler",
                "title": "Scheduler metrics unavailable",
                "message": "Scheduler reliability metrics could not be read; verify schedule configuration and heartbeat storage.",
                "occurred_at": timestamp,
            })

        window_start = checked_at - timedelta(hours=24)
        try:
            failed_events = ControlPlaneAuditEvent.objects.filter(
                success=False,
                occurred_at__gte=window_start,
            )
            failed_count = failed_events.count()
            latest_failure = failed_events.order_by("-occurred_at").values_list("occurred_at", flat=True).first()
        except Exception:
            failed_count = None
            latest_failure = None

        if failed_count is None:
            alerts.append({
                "id": "audit-failure-metrics-unavailable",
                "severity": "warning",
                "source": "audit",
                "title": "Audit failure metrics unavailable",
                "message": "The 24-hour failure metric could not be read; verify database and audit storage health.",
                "occurred_at": timestamp,
            })
        elif failed_count > 0:
            alerts.append({
                "id": "audit-failed-actions-24h",
                "severity": "warning",
                "source": "audit",
                "title": "Failed administrative actions detected",
                "message": f"{failed_count} failed Control Plane audit event(s) were recorded in the last 24 hours.",
                "occurred_at": latest_failure.isoformat() if latest_failure else timestamp,
            })

        status = overall_operations_status(diagnostics)
        if any(alert["severity"] == "critical" for alert in alerts):
            status = "unavailable" if diagnostics["database"]["status"] == "unavailable" else "degraded"
        elif alerts and status == "healthy":
            status = "degraded"

        return Response({
            "checked_at": timestamp,
            "status": status,
            "window": {"hours": 24, "started_at": window_start.isoformat()},
            "diagnostics": {
                key: {
                    "status": value["status"],
                    "latency_ms": value["latency_ms"],
                    "checked_at": value["checked_at"],
                }
                for key, value in diagnostics.items()
            },
            "metrics": {
                "api_route_count": diagnostics["api"].get("details", {}).get("api_route_count"),
                "failed_audit_events_24h": failed_count,
                "background_jobs": {
                    "queues_monitored": job_metrics["queues_monitored"],
                    "jobs_total": job_metrics["jobs_total"],
                    "pending": job_metrics["pending"],
                    "processing": job_metrics["processing"],
                    "failed": job_metrics["failed"],
                    "stale_processing": job_metrics["stale_processing"],
                    "overdue_pending": job_metrics["overdue_pending"],
                } if job_metrics is not None else None,
                "scheduler": schedule_metrics if schedule_metrics is not None else None,
            },
            "alerts": alerts,
            "alert_count": len(alerts),
            "job_monitoring": {
                "status": job_snapshot["status"],
                "queues_monitored": job_metrics["queues_monitored"],
            } if job_snapshot is not None else {"status": "unavailable", "queues_monitored": 0},
            "scheduler_monitoring": {
                "status": schedule_snapshot["status"],
                "schedules_monitored": schedule_metrics["schedules_monitored"],
            } if schedule_snapshot is not None else {"status": "unavailable", "schedules_monitored": 0},
            "note": "Firebase is configuration-checked only; API status reflects route inventory, not an external uptime probe. Background job metrics aggregate only the explicitly registered domain queues; worker process uptime is not probed. Scheduler lateness is evaluated only for configured intervals.",
        })


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileIntegrationsView(APIView):
    """Read-only integration inventory; reports configuration and route evidence only."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = (
            ControlPlanePrincipal.objects.filter(
                user_id=request.user.pk, enabled=True, deleted_at__isnull=True
            ).first()
        )
        if principal is None or not principal.has_permission(ControlPlanePermission.SERVICES_READ):
            return Response({"detail": "Integration monitoring permission is required."}, status=403)

        timestamp = timezone.now().isoformat()
        integrations = []
        route_inventory_available = True
        try:
            routes = route_inventory()
            applications = application_snapshot(routes)
        except Exception:
            routes = []
            applications = []
            route_inventory_available = False

        for app in applications:
            route_count = app["route_count"]
            integrations.append({
                "id": app["id"],
                "name": app["name"],
                "kind": "application_api",
                "status": "registered" if route_count > 0 else "no_routes",
                "route_count": route_count,
                "status_basis": "django_route_inventory",
                "checked_at": timestamp,
                "health_check_performed": False,
            })

        firebase = firebase_configuration_diagnostic(checked_at=timestamp)
        integrations.append({
            "id": "firebase-auth",
            "name": "Firebase configuration",
            "kind": "identity_provider",
            "status": "configured" if firebase["status"] == "healthy" else "not_configured",
            "route_count": None,
            "status_basis": "configuration_check_only",
            "checked_at": timestamp,
            "health_check_performed": False,
        })

        if not route_inventory_available:
            integrations.append({
                "id": "nexora-api-route-inventory",
                "name": "Nexora API route inventory",
                "kind": "platform_api",
                "status": "unavailable",
                "route_count": None,
                "status_basis": "route_inventory_exception",
                "checked_at": timestamp,
                "health_check_performed": False,
            })

        app_integrations = [item for item in integrations if item["kind"] == "application_api"]
        return Response({
            "checked_at": timestamp,
            "summary": {
                "applications_total": len(app_integrations),
                "applications_with_routes": sum(item["status"] == "registered" for item in app_integrations),
                "applications_without_routes": sum(item["status"] == "no_routes" for item in app_integrations),
                "firebase_configuration": "configured" if firebase["status"] == "healthy" else "not_configured",
            },
            "integrations": integrations,
            "sync_monitoring": collect_sync_workflow_discovery_snapshot(),
            "limitations": [
                "Jumlah rute menunjukkan registrasi URL Django, bukan uptime atau keberhasilan permintaan aplikasi.",
                "Firebase hanya diperiksa dari sisi konfigurasi; koneksi jaringan dan operasi autentikasi provider tidak diuji.",
                "Inventaris workflow adalah hasil audit statis, bukan telemetri runtime atau bukti keberhasilan transfer.",
            ],
        })



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileJobsView(APIView):
    """Read-only overview of existing durable background job queues."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = (
            ControlPlanePrincipal.objects.filter(
                user_id=request.user.pk, enabled=True, deleted_at__isnull=True
            ).first()
        )
        if principal is None or not principal.has_permission(ControlPlanePermission.SERVICES_READ):
            return Response({"detail": "Job monitoring permission is required."}, status=403)

        try:
            snapshot = collect_job_monitoring_snapshot()
            snapshot["worker_monitoring"] = collect_worker_execution_snapshot()
            snapshot["schedule_monitoring"] = collect_schedule_reliability_snapshot()
        except Exception:
            return Response(
                {"detail": "Background job, worker and scheduler metrics are temporarily unavailable."},
                status=503,
            )
        return Response(snapshot)


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileNexverseUploadsView(APIView):
    """Read-only Nexverse upload lifecycle metrics for authorized operators."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        principal = ControlPlanePrincipal.objects.filter(
            user_id=request.user.pk, enabled=True, deleted_at__isnull=True
        ).first()
        if principal is None or not principal.has_permission(ControlPlanePermission.SERVICES_READ):
            return Response({"detail": "Upload monitoring permission is required."}, status=403)
        try:
            snapshot = collect_nexverse_upload_snapshot()
            can_read_audit = principal.has_permission(ControlPlanePermission.AUDIT_READ)
            snapshot["actions"] = {
                "can_reconcile": principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE),
                "can_view_action_history": can_read_audit,
            }
            snapshot["operator_actions"] = []
            snapshot["operator_action_monitoring"] = None
            if can_read_audit:
                try:
                    snapshot["operator_action_monitoring"] = collect_operator_action_monitoring_snapshot()
                except Exception:
                    snapshot["operator_action_monitoring"] = {
                        "status": "unavailable",
                        "summary": None,
                        "alerts": [],
                        "limitations": ["Sinyal anomali sementara tidak tersedia; data upload dan riwayat audit tetap terpisah."],
                    }
            if can_read_audit:
                actions = (
                    ControlPlaneOperatorAction.objects.select_related("actor")
                    .filter(action_type="nexverse_upload_reconcile")
                    .order_by("-created_at")[:20]
                )
                snapshot["operator_actions"] = [{
                    "id": str(action.pk),
                    "session_id": str(action.target_session_id),
                    "action_type": action.action_type,
                    "status": action.status,
                    "response_status": action.response_status,
                    "actor_email": action.actor.email or "Tidak diketahui",
                    "occurred_at": action.created_at.isoformat(),
                } for action in actions]
            return Response(snapshot)
        except Exception:
            return Response(
                {"detail": "Nexverse upload metrics are temporarily unavailable."},
                status=503,
            )



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileNexverseUploadReconcileView(APIView):
    """Operator-triggered provider status reconciliation; never retries upload bytes."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        principal = ControlPlanePrincipal.objects.filter(
            user_id=request.user.pk, enabled=True, deleted_at__isnull=True
        ).first()
        if principal is None or not principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE):
            return Response({"detail": "Upload recovery requires operations.manage permission."}, status=403)

        if request.data not in ({}, None):
            return Response({"detail": "This operation does not accept a request payload."}, status=400)

        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._:-]{16,128}", idempotency_key):
            return Response(
                {"detail": "A valid Idempotency-Key header (16-128 safe characters) is required."},
                status=400,
            )

        key_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        fingerprint = hashlib.sha256(
            f"nexverse-upload-reconcile:{session_id}".encode("utf-8")
        ).hexdigest()

        from django.db import transaction

        with transaction.atomic():
            existing_action = (
                ControlPlaneOperatorAction.objects.select_for_update()
                .filter(actor=principal.user, idempotency_key_hash=key_hash)
                .first()
            )
            if existing_action is not None:
                if existing_action.request_fingerprint != fingerprint:
                    target_session = NexverseUploadSession.objects.filter(
                        pk=session_id, deleted_at__isnull=True
                    ).first()
                    record_control_plane_audit(
                        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT,
                        actor=principal.user,
                        target=target_session.owner if target_session else None,
                        success=False,
                        metadata={
                            "action_id": str(existing_action.pk),
                            "session_id": str(session_id),
                            "reason_code": "idempotency_key_reused_for_different_request",
                        },
                    )
                    return Response(
                        {"detail": "Idempotency-Key was already used for a different operation."},
                        status=409,
                    )
                if existing_action.status == ControlPlaneOperatorAction.Status.COMPLETED:
                    return Response(
                        existing_action.response_payload or {},
                        status=existing_action.response_status or 200,
                        headers={"Idempotency-Replayed": "true"},
                    )
                return Response(
                    {"detail": "An operation with this Idempotency-Key is still processing."},
                    status=409,
                )

            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                status=NexverseUploadSession.Status.CREATED,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Active upload session not found."}, status=404)
            if session.expires_at <= timezone.now():
                return Response({"detail": "Upload session has expired; reconciliation is not available."}, status=410)
            if not session.resumable_session_uri_encrypted:
                return Response({"detail": "This session has no provider resumable upload to reconcile."}, status=409)

            action, created = ControlPlaneOperatorAction.objects.get_or_create(
                actor=principal.user,
                idempotency_key_hash=key_hash,
                defaults={
                    "request_fingerprint": fingerprint,
                    "action_type": "nexverse_upload_reconcile",
                    "target_session_id": session.pk,
                },
            )
            if not created:
                action = ControlPlaneOperatorAction.objects.select_for_update().get(pk=action.pk)
                if action.request_fingerprint != fingerprint:
                    record_control_plane_audit(
                        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_RECOVERY_CONFLICT,
                        actor=principal.user,
                        target=session.owner,
                        success=False,
                        metadata={
                            "action_id": str(action.pk),
                            "session_id": str(session.pk),
                            "reason_code": "idempotency_key_reused_for_different_request",
                        },
                    )
                    return Response(
                        {"detail": "Idempotency-Key was already used for a different operation."},
                        status=409,
                    )
                if action.status == ControlPlaneOperatorAction.Status.COMPLETED:
                    return Response(
                        action.response_payload or {},
                        status=action.response_status or 200,
                        headers={"Idempotency-Replayed": "true"},
                    )
                return Response(
                    {"detail": "An operation with this Idempotency-Key is still processing."},
                    status=409,
                )

            try:
                storage = FirebaseProviderRegistry().storage()
                state = GoogleCloudResumableUploadTransport(storage.bucket).get_status(
                    session.resumable_session_uri_encrypted,
                    expected_size_bytes=session.expected_size_bytes,
                )
            except Exception as exc:
                failure_payload = {
                    "detail": "Provider status could not be reconciled. No upload data was retried."
                }
                record_control_plane_audit(
                    event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
                    actor=principal.user,
                    target=session.owner,
                    success=False,
                    metadata={
                        "action_id": str(action.pk),
                        "session_id": str(session.pk),
                        "action_type": action.action_type,
                        "failure_stage": "operator_reconcile",
                        "error_type": exc.__class__.__name__[:64],
                    },
                )
                action.status = ControlPlaneOperatorAction.Status.COMPLETED
                action.response_status = 502
                action.response_payload = failure_payload
                action.save(update_fields=("status", "response_status", "response_payload", "updated_at"))
                return Response(failure_payload, status=502)

            session.resumable_offset_bytes = state.acknowledged_offset_bytes
            session.save(update_fields=("resumable_offset_bytes", "updated_at"))
            response_payload = {
                "session_id": str(session.pk),
                "acknowledged_bytes": state.acknowledged_offset_bytes,
                "expected_bytes": session.expected_size_bytes,
                "complete": bool(state.complete),
                "asset_status": session.status,
                "detail": "Provider offset reconciled. Upload completion must still be verified separately.",
            }
            record_control_plane_audit(
                event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_RECONCILED,
                actor=principal.user,
                target=session.owner,
                success=True,
                metadata={
                    "action_id": str(action.pk),
                    "session_id": str(session.pk),
                    "action_type": action.action_type,
                    "acknowledged_bytes": state.acknowledged_offset_bytes,
                    "expected_bytes": session.expected_size_bytes,
                    "provider_complete": bool(state.complete),
                },
            )
            action.status = ControlPlaneOperatorAction.Status.COMPLETED
            action.response_status = 200
            action.response_payload = response_payload
            action.save(update_fields=("status", "response_status", "response_payload", "updated_at"))
            return Response(response_payload)



@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileSecurityIncidentsView(APIView):
    """Permission-gated incident intake and triage over existing anomaly signals."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _principal(user):
        return ControlPlanePrincipal.objects.filter(
            user_id=user.pk, enabled=True, deleted_at__isnull=True
        ).first()

    @staticmethod
    def _serialize(incident):
        return {
            "id": str(incident.pk),
            "alert_id": incident.alert_id,
            "source": incident.source,
            "severity": incident.severity,
            "title": incident.title,
            "summary": incident.summary,
            "status": incident.status,
            "assigned_to": (
                {"user_id": str(incident.assigned_to_id), "email": incident.assigned_to.email}
                if incident.assigned_to_id else None
            ),
            "created_by": incident.created_by.email,
            "notes": incident.notes,
            "resolution_code": incident.resolution_code or None,
            "created_at": incident.created_at.isoformat(),
            "updated_at": incident.updated_at.isoformat(),
            "acknowledged_at": incident.acknowledged_at.isoformat() if incident.acknowledged_at else None,
            "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
            "acknowledgement_due_at": incident.acknowledgement_due_at.isoformat() if incident.acknowledgement_due_at else None,
            "resolution_due_at": incident.resolution_due_at.isoformat() if incident.resolution_due_at else None,
            "escalation_level": incident.escalation_level,
            "escalated_at": incident.escalated_at.isoformat() if incident.escalated_at else None,
        }

    @staticmethod
    def _push_delivery_summary(notification):
        from .security_incidents import ControlPlaneIncidentPushDelivery

        statuses = list(notification.push_deliveries.values_list("status", flat=True))
        counts = {
            status: statuses.count(status)
            for status in ControlPlaneIncidentPushDelivery.Status.values
        }
        if counts["pending"] or counts["sending"] or counts["retry"]:
            status = "pending"
        elif counts["sent"] and (counts["failed"] or counts["skipped"]):
            status = "partial"
        elif counts["failed"]:
            status = "failed"
        elif counts["sent"]:
            status = "sent"
        elif counts["skipped"]:
            status = "skipped"
        else:
            status = "not_registered"
        return {"status": status, "devices": len(statuses), "counts": counts}

    def get(self, request):
        principal = self._principal(request.user)
        if principal is None or not any(principal.has_permission(permission) for permission in (
            ControlPlanePermission.SECURITY_READ,
            ControlPlanePermission.AUDIT_READ,
            ControlPlanePermission.OPERATIONS_MANAGE,
        )):
            return Response({"detail": "Security incident access is required."}, status=403)

        from .security_incidents import ControlPlaneIncidentNotification, ControlPlaneSecurityIncident

        status_filter = request.query_params.get("status", "").strip()
        valid_statuses = set(ControlPlaneSecurityIncident.Status.values)
        if status_filter and status_filter not in valid_statuses:
            return Response({"detail": "Unknown incident status."}, status=400)
        incidents = ControlPlaneSecurityIncident.objects.select_related(
            "assigned_to", "created_by"
        ).order_by("-updated_at")[:100]
        if status_filter:
            incidents = ControlPlaneSecurityIncident.objects.select_related(
                "assigned_to", "created_by"
            ).filter(status=status_filter).order_by("-updated_at")[:100]
        try:
            monitoring = collect_operator_action_monitoring_snapshot()
            signals = monitoring["alerts"]
        except Exception:
            signals = []
        can_manage_incidents = principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
        can_read_notifications = can_manage_incidents or principal.has_permission(ControlPlanePermission.SECURITY_MANAGE)
        assignable_operators = []
        if can_manage_incidents:
            assignable_operators = [
                {"user_id": str(item.user_id), "email": item.user.email, "role": item.role}
                for item in ControlPlanePrincipal.objects.filter(
                    enabled=True, deleted_at__isnull=True
                ).select_related("user").order_by("user__email")
                if item.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
                or item.has_permission(ControlPlanePermission.SECURITY_MANAGE)
            ]
        notifications = []
        if can_read_notifications:
            notifications = [
                {
                    "id": str(item.pk),
                    "incident_id": str(item.incident_id),
                    "level": item.level,
                    "title": item.title,
                    "body": item.body,
                    "created_at": item.created_at.isoformat(),
                    "read_at": item.read_at.isoformat() if item.read_at else None,
                    "push_delivery": self._push_delivery_summary(item),
                }
                for item in ControlPlaneIncidentNotification.objects.filter(
                    recipient=principal.user
                ).select_related("incident").order_by("-created_at")[:30]
            ]
        return Response({
            "checked_at": timezone.now().isoformat(),
            "signals": signals,
            "incidents": [self._serialize(item) for item in incidents],
            "notifications": notifications,
            "unread_notification_count": sum(item["read_at"] is None for item in notifications),
            "assignable_operators": assignable_operators,
            "actions": {"can_manage": can_manage_incidents, "can_read_notifications": can_read_notifications},
            "limitations": [
                "Sinyal adalah heuristik operasional, bukan bukti fraud atau kompromi.",
                "Pembuatan kasus tidak memblokir operator atau mengubah lifecycle aplikasi.",
                "Kasus dan catatan triage tidak menggantikan audit event append-only.",
            ],
        })

    def post(self, request):
        principal = self._principal(request.user)
        if principal is None or not principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE):
            return Response({"detail": "Incident triage requires operations.manage permission."}, status=403)
        if not isinstance(request.data, dict) or set(request.data) != {"alert_id"}:
            return Response({"detail": "Only alert_id is accepted."}, status=400)
        alert_id = request.data.get("alert_id")
        if not isinstance(alert_id, str) or len(alert_id) > 80:
            return Response({"detail": "A valid alert_id is required."}, status=400)

        from django.db import transaction
        from .security_incidents import ControlPlaneSecurityIncident

        try:
            active_alerts = collect_operator_action_monitoring_snapshot()["alerts"]
        except Exception:
            return Response({"detail": "Anomaly signals are temporarily unavailable."}, status=503)
        alert = next((item for item in active_alerts if item["id"] == alert_id), None)
        if alert is None:
            return Response({"detail": "The selected signal is no longer active."}, status=409)

        now = timezone.now()
        bucket = now.strftime("%Y%m%d") if alert_id.endswith("24h") else now.strftime("%Y%m%d%H")
        source_key = f"{alert_id}:{bucket}"
        with transaction.atomic():
            incident, created = ControlPlaneSecurityIncident.objects.get_or_create(
                source_key=source_key,
                defaults={
                    "alert_id": alert_id,
                    "source": "operator_action_anomaly",
                    "severity": alert["severity"],
                    "title": alert["title"][:180],
                    "summary": alert["message"][:500],
                    "created_by": principal.user,
                    "created_at": now,
                },
            )
            if created:
                from .incident_escalation import set_incident_sla_deadlines
                set_incident_sla_deadlines(incident, now=now)
                incident.save(update_fields=["acknowledgement_due_at", "resolution_due_at"])
                record_control_plane_audit(
                    event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_CREATED,
                    actor=principal.user,
                    success=True,
                    metadata={
                        "incident_id": str(incident.pk),
                        "alert_id": alert_id,
                        "severity": incident.severity,
                    },
                )
        return Response(
            {"incident": self._serialize(incident), "created": created},
            status=201 if created else 200,
        )


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileSecurityIncidentDetailView(APIView):
    """Audited state transitions, assignment and bounded operator notes."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, incident_id):
        principal = ControlPlanePrincipal.objects.filter(
            user_id=request.user.pk, enabled=True, deleted_at__isnull=True
        ).first()
        if principal is None or not principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE):
            return Response({"detail": "Incident triage requires operations.manage permission."}, status=403)
        if not isinstance(request.data, dict):
            return Response({"detail": "Request body must be an object."}, status=400)
        allowed = {"status", "assigned_to_user_id", "note", "resolution_code"}
        if set(request.data) - allowed or not request.data:
            return Response({"detail": "Unsupported or empty incident update."}, status=400)

        from django.db import transaction
        from .security_incidents import ControlPlaneSecurityIncident

        with transaction.atomic():
            incident = ControlPlaneSecurityIncident.objects.select_for_update().filter(pk=incident_id).first()
            if incident is None:
                return Response({"detail": "Security incident not found."}, status=404)
            before_status = incident.status
            changed = []
            next_status = request.data.get("status")
            transitions = {
                ControlPlaneSecurityIncident.Status.OPEN: {
                    ControlPlaneSecurityIncident.Status.ACKNOWLEDGED,
                    ControlPlaneSecurityIncident.Status.INVESTIGATING,
                    ControlPlaneSecurityIncident.Status.RESOLVED,
                    ControlPlaneSecurityIncident.Status.FALSE_POSITIVE,
                },
                ControlPlaneSecurityIncident.Status.ACKNOWLEDGED: {
                    ControlPlaneSecurityIncident.Status.INVESTIGATING,
                    ControlPlaneSecurityIncident.Status.RESOLVED,
                    ControlPlaneSecurityIncident.Status.FALSE_POSITIVE,
                },
                ControlPlaneSecurityIncident.Status.INVESTIGATING: {
                    ControlPlaneSecurityIncident.Status.RESOLVED,
                    ControlPlaneSecurityIncident.Status.FALSE_POSITIVE,
                },
                ControlPlaneSecurityIncident.Status.RESOLVED: set(),
                ControlPlaneSecurityIncident.Status.FALSE_POSITIVE: set(),
            }
            if next_status is not None:
                if next_status not in transitions.get(incident.status, set()):
                    return Response({"detail": "Invalid incident status transition."}, status=409)
                incident.status = next_status
                changed.append("status")
                if next_status == ControlPlaneSecurityIncident.Status.ACKNOWLEDGED:
                    incident.acknowledged_at = timezone.now()
                if next_status in {
                    ControlPlaneSecurityIncident.Status.RESOLVED,
                    ControlPlaneSecurityIncident.Status.FALSE_POSITIVE,
                }:
                    resolution = request.data.get("resolution_code")
                    allowed_codes = {"confirmed_issue", "mitigated", "no_action_required", "false_positive"}
                    if resolution not in allowed_codes:
                        return Response({"detail": "A valid resolution_code is required when closing an incident."}, status=400)
                    if next_status == ControlPlaneSecurityIncident.Status.FALSE_POSITIVE and resolution != "false_positive":
                        return Response({"detail": "False-positive closure requires the false_positive resolution code."}, status=400)
                    if next_status == ControlPlaneSecurityIncident.Status.RESOLVED and resolution == "false_positive":
                        return Response({"detail": "Resolved incidents require a non-false-positive resolution code."}, status=400)
                    incident.resolution_code = resolution
                    incident.resolved_at = timezone.now()
                    changed.append("resolution_code")
            elif "resolution_code" in request.data:
                return Response({"detail": "resolution_code can only be set during closure."}, status=400)

            if "assigned_to_user_id" in request.data:
                user_id = request.data["assigned_to_user_id"]
                if user_id in (None, ""):
                    incident.assigned_to = None
                elif isinstance(user_id, str):
                    assignee = ControlPlanePrincipal.objects.select_related("user").filter(
                        user_id=user_id, enabled=True, deleted_at__isnull=True
                    ).first()
                    if assignee is None or not (
                        assignee.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
                        or assignee.has_permission(ControlPlanePermission.SECURITY_MANAGE)
                    ):
                        return Response({"detail": "Assignee must be an enabled security or operations manager."}, status=400)
                    incident.assigned_to = assignee.user
                else:
                    return Response({"detail": "assigned_to_user_id must be a string or null."}, status=400)
                changed.append("assignment")

            note = request.data.get("note")
            if note is not None:
                if not isinstance(note, str) or not note.strip() or len(note.strip()) > 1000:
                    return Response({"detail": "note must contain 1-1000 characters."}, status=400)
                entry = f"[{timezone.now().isoformat()}] {note.strip()}"
                incident.notes = (f"{incident.notes}\n" if incident.notes else "") + entry
                if len(incident.notes) > 12000:
                    return Response({"detail": "Incident notes reached the maximum size."}, status=400)
                changed.append("note_added")

            if not changed:
                return Response({"detail": "No supported change was supplied."}, status=400)
            incident.updated_by = principal.user
            incident.save()
            record_control_plane_audit(
                event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_UPDATED,
                actor=principal.user,
                success=True,
                metadata={
                    "incident_id": str(incident.pk),
                    "status_before": before_status,
                    "status_after": incident.status,
                    "changed_fields": changed,
                },
            )
        return Response({"incident": ControlCenterMobileSecurityIncidentsView._serialize(incident)})


@method_decorator(never_cache, name="dispatch")
class ControlCenterMobileIncidentNotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, notification_id):
        principal = ControlPlanePrincipal.objects.filter(
            user_id=request.user.pk, enabled=True, deleted_at__isnull=True
        ).first()
        if principal is None or not (
            principal.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
            or principal.has_permission(ControlPlanePermission.SECURITY_MANAGE)
        ):
            return Response({"detail": "Incident notification access is required."}, status=403)
        from .security_incidents import ControlPlaneIncidentNotification

        notification = ControlPlaneIncidentNotification.objects.filter(
            pk=notification_id, recipient=principal.user
        ).first()
        if notification is None:
            return Response({"detail": "Incident notification not found."}, status=404)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
            record_control_plane_audit(
                event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_NOTIFICATION_READ,
                actor=principal.user,
                success=True,
                metadata={
                    "notification_id": str(notification.pk),
                    "incident_id": str(notification.incident_id),
                    "level": notification.level,
                },
            )
        return Response({
            "id": str(notification.pk),
            "read_at": notification.read_at.isoformat(),
        })
