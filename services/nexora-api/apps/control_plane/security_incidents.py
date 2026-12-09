from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone


class ControlPlaneSecurityIncident(models.Model):
    class Severity(models.TextChoices):
        CRITICAL = "critical", "Critical"
        WARNING = "warning", "Warning"
        INFO = "info", "Informational"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        INVESTIGATING = "investigating", "Investigating"
        RESOLVED = "resolved", "Resolved"
        FALSE_POSITIVE = "false_positive", "False positive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    alert_id = models.CharField(max_length=80)
    source_key = models.CharField(max_length=120, unique=True)
    source = models.CharField(max_length=64)
    severity = models.CharField(max_length=16, choices=Severity.choices)
    title = models.CharField(max_length=180)
    summary = models.CharField(max_length=500)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN, db_index=True)
    assigned_to = models.ForeignKey(
        "identity.NexoraUser", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_control_plane_incidents",
    )
    created_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="created_control_plane_incidents",
    )
    updated_by = models.ForeignKey(
        "identity.NexoraUser", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="updated_control_plane_incidents",
    )
    notes = models.TextField(blank=True, default="")
    resolution_code = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "control_plane_security_incidents"
        ordering = ("-updated_at", "-id")
        indexes = [
            models.Index(fields=("status", "-updated_at"), name="cp_incident_status_updated_idx"),
            models.Index(fields=("assigned_to", "status"), name="cp_incident_assignee_status_idx"),
        ]
