from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .audit import ControlPlaneAuditEventType, record_control_plane_audit
from .models import ControlPlanePermission, ControlPlanePrincipal
from .security_incidents import ControlPlaneIncidentNotification, ControlPlaneSecurityIncident


SLA_MINUTES = {
    ControlPlaneSecurityIncident.Severity.CRITICAL: {"ack": 15, "resolve": 60},
    ControlPlaneSecurityIncident.Severity.WARNING: {"ack": 60, "resolve": 240},
    ControlPlaneSecurityIncident.Severity.INFO: {"ack": 240, "resolve": 1440},
}


def set_incident_sla_deadlines(incident, *, now=None):
    started_at = now or incident.created_at or timezone.now()
    policy = SLA_MINUTES.get(incident.severity, SLA_MINUTES[ControlPlaneSecurityIncident.Severity.WARNING])
    incident.acknowledgement_due_at = started_at + timedelta(minutes=policy["ack"])
    incident.resolution_due_at = started_at + timedelta(minutes=policy["resolve"])


def _notification_recipients(incident):
    if incident.assigned_to_id:
        assigned = ControlPlanePrincipal.objects.filter(
            user_id=incident.assigned_to_id, enabled=True, deleted_at__isnull=True
        ).select_related("user")
        assignee = assigned.first() if assigned.exists() else None
        if assignee and (
            assignee.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
            or assignee.has_permission(ControlPlanePermission.SECURITY_MANAGE)
        ):
            return [assignee.user]
    principals = ControlPlanePrincipal.objects.filter(
        enabled=True, deleted_at__isnull=True
    ).select_related("user")
    return [
        item.user for item in principals
        if item.has_permission(ControlPlanePermission.OPERATIONS_MANAGE)
        or item.has_permission(ControlPlanePermission.SECURITY_MANAGE)
    ]


def process_due_security_incident_escalations(*, limit=100, now=None):
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    current = now or timezone.now()
    candidates = ControlPlaneSecurityIncident.objects.filter(
        status__in=(
            ControlPlaneSecurityIncident.Status.OPEN,
            ControlPlaneSecurityIncident.Status.ACKNOWLEDGED,
            ControlPlaneSecurityIncident.Status.INVESTIGATING,
        ),
        escalation_level__lt=2,
    ).order_by("created_at", "id")[:limit]

    escalated = 0
    for candidate in candidates:
        with transaction.atomic():
            incident = ControlPlaneSecurityIncident.objects.select_for_update().filter(pk=candidate.pk).first()
            if incident is None or incident.status in {
                ControlPlaneSecurityIncident.Status.RESOLVED,
                ControlPlaneSecurityIncident.Status.FALSE_POSITIVE,
            }:
                continue
            if incident.acknowledgement_due_at is None or incident.resolution_due_at is None:
                set_incident_sla_deadlines(incident)
                incident.save(update_fields=["acknowledgement_due_at", "resolution_due_at"])
            if incident.status == ControlPlaneSecurityIncident.Status.OPEN and incident.escalation_level == 0:
                due_at = incident.acknowledgement_due_at
                level = ControlPlaneIncidentNotification.Level.ACKNOWLEDGEMENT_OVERDUE
                title = "Respons awal insiden terlambat"
                body = "Insiden keamanan belum diakui sebelum batas waktu respons."
                due_type = "acknowledgement"
            elif incident.escalation_level < 2:
                due_at = incident.resolution_due_at
                level = ControlPlaneIncidentNotification.Level.RESOLUTION_OVERDUE
                title = "Penyelesaian insiden terlambat"
                body = "Insiden keamanan belum diselesaikan sebelum batas waktu penanganan."
                due_type = "resolution"
            else:
                continue
            if due_at is None or current < due_at:
                continue

            incident.escalation_level = int(level)
            incident.escalated_at = current
            incident.save(update_fields=["escalation_level", "escalated_at", "updated_at"])
            recipients = _notification_recipients(incident)
            for recipient in recipients:
                ControlPlaneIncidentNotification.objects.get_or_create(
                    incident=incident,
                    recipient=recipient,
                    level=level,
                    defaults={"title": title, "body": body},
                )
            record_control_plane_audit(
                event_type=ControlPlaneAuditEventType.SECURITY_INCIDENT_ESCALATED,
                actor=None,
                success=True,
                metadata={
                    "incident_id": str(incident.pk),
                    "severity": incident.severity,
                    "escalation_level": int(level),
                    "due_type": due_type,
                    "notification_recipient_count": len(recipients),
                },
            )
            escalated += 1
    return escalated
