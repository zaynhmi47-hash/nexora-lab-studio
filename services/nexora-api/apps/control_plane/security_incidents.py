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
    acknowledgement_due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    resolution_due_at = models.DateTimeField(null=True, blank=True)
    escalation_level = models.PositiveSmallIntegerField(default=0)
    escalated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "control_plane_security_incidents"
        ordering = ("-updated_at", "-id")
        indexes = [
            models.Index(fields=("status", "-updated_at"), name="cp_incident_status_updated_idx"),
            models.Index(fields=("assigned_to", "status"), name="cp_inc_assignee_status_idx"),
        ]

 
class ControlPlaneIncidentNotification(models.Model):
    class Level(models.IntegerChoices):
        ACKNOWLEDGEMENT_OVERDUE = 1, "Acknowledgement overdue"
        RESOLUTION_OVERDUE = 2, "Resolution overdue"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(
        ControlPlaneSecurityIncident, on_delete=models.CASCADE,
        related_name="notifications",
    )
    recipient = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="control_plane_incident_notifications",
    )
    level = models.PositiveSmallIntegerField(choices=Level.choices)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=320)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "control_plane_incident_notifications"
        constraints = [
            models.UniqueConstraint(
                fields=("incident", "recipient", "level"),
                name="cp_inc_notif_inc_rec_level_uniq",
            )
        ]
        indexes = [
            models.Index(fields=("recipient", "read_at", "-created_at"), name="cp_inc_notif_rec_read_idx"),
        ]


class ControlPlaneIncidentPushDelivery(models.Model):
    """Per-device durable delivery receipt; never stores the plaintext push token."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENDING = "sending", "Sending"
        RETRY = "retry", "Retry scheduled"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.ForeignKey(
        ControlPlaneIncidentNotification, on_delete=models.CASCADE,
        related_name="push_deliveries",
    )
    device = models.ForeignKey(
        "identity.IdentityDevice", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="control_plane_push_deliveries",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    provider_message_id = models.CharField(max_length=180, blank=True, default="")
    last_error_code = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        db_table = "control_plane_incident_push_deliveries"
        constraints = [
            models.UniqueConstraint(
                fields=("notification", "device"),
                name="cp_inc_push_notif_device_uniq",
            )
        ]
        indexes = [
            models.Index(fields=("status", "next_attempt_at"), name="cp_inc_push_status_due_idx"),
            models.Index(fields=("device", "status"), name="cp_inc_push_device_status_idx"),
        ]
