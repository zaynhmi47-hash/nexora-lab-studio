from __future__ import annotations

import uuid

from django.db import models

from apps.core.models import AuditableBaseModel


class ControlPlaneRole(models.TextChoices):
    OWNER = "owner", "Owner"
    PLATFORM_ADMIN = "platform_admin", "Platform Admin"
    SECURITY_ADMIN = "security_admin", "Security Admin"
    AUDITOR = "auditor", "Auditor"


class ControlPlanePermission(models.TextChoices):
    DASHBOARD_READ = "dashboard.read", "View dashboard"
    APPLICATIONS_READ = "applications.read", "View applications"
    SERVICES_READ = "services.read", "View services"
    USERS_READ = "users.read", "View users"
    SECURITY_READ = "security.read", "View security"
    SECURITY_MANAGE = "security.manage", "Manage security"
    AUDIT_READ = "audit.read", "View audit logs"
    OPERATIONS_MANAGE = "operations.manage", "Manage operations"
    CONFIGURATION_MANAGE = "configuration.manage", "Manage configuration"


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ControlPlaneRole.OWNER: frozenset(ControlPlanePermission.values),
    ControlPlaneRole.PLATFORM_ADMIN: frozenset({
        ControlPlanePermission.DASHBOARD_READ,
        ControlPlanePermission.APPLICATIONS_READ,
        ControlPlanePermission.SERVICES_READ,
        ControlPlanePermission.USERS_READ,
        ControlPlanePermission.OPERATIONS_MANAGE,
    }),
    ControlPlaneRole.SECURITY_ADMIN: frozenset({
        ControlPlanePermission.DASHBOARD_READ,
        ControlPlanePermission.USERS_READ,
        ControlPlanePermission.SECURITY_READ,
        ControlPlanePermission.SECURITY_MANAGE,
        ControlPlanePermission.AUDIT_READ,
    }),
    ControlPlaneRole.AUDITOR: frozenset({
        ControlPlanePermission.DASHBOARD_READ,
        ControlPlanePermission.APPLICATIONS_READ,
        ControlPlanePermission.SERVICES_READ,
        ControlPlanePermission.SECURITY_READ,
        ControlPlanePermission.AUDIT_READ,
    }),
}


class ControlPlanePrincipal(AuditableBaseModel):
    """Explicit identity and authorization boundary for the internal Control Center."""

    user = models.OneToOneField(
        "identity.NexoraUser",
        on_delete=models.CASCADE,
        related_name="control_plane_principal",
    )
    role = models.CharField(
        max_length=32,
        choices=ControlPlaneRole.choices,
        default=ControlPlaneRole.OWNER,
        db_index=True,
    )
    enabled = models.BooleanField(default=True, db_index=True)
    last_authenticated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "control_plane_principals"

    def __str__(self) -> str:
        return f"ControlPlanePrincipal<{self.user_id}>"

    def has_permission(self, permission: str) -> bool:
        if not self.enabled or self.deleted_at is not None:
            return False
        return permission in ROLE_PERMISSIONS.get(self.role, frozenset())


class ControlPlaneOperatorAction(models.Model):
    """Durable idempotency receipt for privileged Control Plane operations."""

    class Status(models.TextChoices):
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        "identity.NexoraUser",
        on_delete=models.PROTECT,
        related_name="control_plane_operator_actions",
    )
    idempotency_key_hash = models.CharField(max_length=64)
    request_fingerprint = models.CharField(max_length=64)
    action_type = models.CharField(max_length=64)
    target_session_id = models.UUIDField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PROCESSING)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    response_payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "control_plane_operator_actions"
        constraints = [
            models.UniqueConstraint(
                fields=("actor", "idempotency_key_hash"),
                name="control_plane_operator_idem_unique",
            )
        ]
        indexes = [
            models.Index(fields=("action_type", "-created_at"), name="cp_operator_action_type_idx"),
            models.Index(fields=("target_session_id", "-created_at"), name="cp_operator_target_idx"),
            models.Index(fields=("actor", "-created_at"), name="cp_operator_actor_created_idx"),
        ]


class ControlPlaneBootstrapState(models.Model):
    """Persistent one-time gate for first-owner bootstrap."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    locked = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "control_plane_bootstrap_state"

    def __str__(self) -> str:
        return f"ControlPlaneBootstrapState<locked={self.locked}>"


class ControlPlaneWorkerHeartbeat(models.Model):
    """Last execution evidence for a named worker or scheduled command."""

    class ComponentType(models.TextChoices):
        WORKER = "worker", "Worker"
        SCHEDULER = "scheduler", "Scheduler"

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    component_id = models.SlugField(max_length=100)
    instance_id = models.CharField(max_length=100, default="default")
    application = models.CharField(max_length=40)
    name = models.CharField(max_length=120)
    component_type = models.CharField(max_length=16, choices=ComponentType.choices)
    status = models.CharField(max_length=16, choices=Status.choices)
    last_started_at = models.DateTimeField()
    last_finished_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error_type = models.CharField(max_length=64, blank=True)
    run_count = models.PositiveBigIntegerField(default=0)

    class Meta:
        db_table = "control_plane_worker_heartbeats"
        constraints = [
            models.UniqueConstraint(
                fields=("component_id", "instance_id"),
                name="control_plane_worker_instance_unique",
            )
        ]
        indexes = [
            models.Index(fields=("application", "component_type", "status")),
            models.Index(fields=("last_started_at",)),
        ]

    def __str__(self) -> str:
        return f"ControlPlaneWorkerHeartbeat<{self.component_id}:{self.instance_id}>"


# Keep the audit model in the app registry without coupling audit services to authorization models.
from .audit import ControlPlaneAuditEvent  # noqa: E402,F401


# Register the incident triage model with Django without coupling the audit module.
from .security_incidents import (  # noqa: E402,F401
    ControlPlaneIncidentNotification,
    ControlPlaneIncidentPushDelivery,
    ControlPlaneSecurityIncident,
)
