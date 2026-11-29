from django.db import transaction
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.context import get_request_context
from apps.health.models import HealthAccessAuditEvent, HealthProfile, VitalMeasurement
from apps.health.services.access import can_access_profile


READ_SCOPE = "vitals.read"
WRITE_SCOPE = "vitals.write"


def _audit(*, actor, profile, action, measurement):
    context = get_request_context()
    HealthAccessAuditEvent.objects.create(
        profile=profile,
        actor=actor,
        subject=profile.owner,
        grantee=actor,
        action=action,
        purpose="vital_measurement_management",
        scopes=[READ_SCOPE if action == HealthAccessAuditEvent.Action.VITAL_READ else WRITE_SCOPE],
        policy_version="health-vitals-policy-v1",
        correlation_id=context.correlation_id or "",
        details={"resource": "vital_measurement", "resource_id": str(measurement.pk)},
    )


def get_accessible_vital_measurements(*, actor, profile):
    if not can_access_profile(actor=actor, profile=profile, scope=READ_SCOPE):
        raise NotFound("Health profile is not available.")
    return VitalMeasurement.objects.filter(
        profile=profile,
        deleted_at__isnull=True,
    ).select_related("recorded_by").order_by("-measured_at", "-created_at")


@transaction.atomic
def create_vital_measurement(*, actor, profile, **validated_data):
    if not can_access_profile(actor=actor, profile=profile, scope=WRITE_SCOPE):
        raise PermissionDenied("Explicit vitals.write access is required.")
    measurement = VitalMeasurement.objects.create(
        profile=profile,
        recorded_by=actor,
        **validated_data,
    )
    _audit(actor=actor, profile=profile, action=HealthAccessAuditEvent.Action.VITAL_CREATED, measurement=measurement)
    return measurement


@transaction.atomic
def record_vital_measurement_read(*, actor, measurement):
    _audit(actor=actor, profile=measurement.profile, action=HealthAccessAuditEvent.Action.VITAL_READ, measurement=measurement)
