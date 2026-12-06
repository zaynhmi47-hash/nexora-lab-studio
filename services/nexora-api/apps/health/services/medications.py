from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.context import get_request_context
from apps.health.models import HealthAccessAuditEvent, Medication, MedicationDoseLog
from apps.health.services.access import can_access_profile


READ_SCOPE = "medications.read"
WRITE_SCOPE = "medications.write"


def _audit(*, actor, profile, action, resource, resource_id):
    context = get_request_context()
    HealthAccessAuditEvent.objects.create(
        profile=profile,
        actor=actor,
        subject=profile.owner,
        grantee=actor,
        action=action,
        purpose="medication_management",
        scopes=[READ_SCOPE if action in {
            HealthAccessAuditEvent.Action.MEDICATION_READ,
            HealthAccessAuditEvent.Action.DOSE_READ,
        } else WRITE_SCOPE],
        policy_version="health-medications-policy-v1",
        correlation_id=context.correlation_id or "",
        details={"resource": resource, "resource_id": str(resource_id)},
    )


def get_accessible_medications(*, actor, profile):
    if not can_access_profile(actor=actor, profile=profile, scope=READ_SCOPE):
        raise NotFound("Health profile is not available.")
    return Medication.objects.filter(profile=profile, deleted_at__isnull=True).select_related("recorded_by")


@transaction.atomic
def create_medication(*, actor, profile, **validated_data):
    if not can_access_profile(actor=actor, profile=profile, scope=WRITE_SCOPE):
        raise PermissionDenied("Explicit medications.write access is required.")
    medication = Medication(profile=profile, recorded_by=actor, **validated_data)
    medication.full_clean(exclude=["profile", "recorded_by"])
    medication.save()
    _audit(actor=actor, profile=profile, action=HealthAccessAuditEvent.Action.MEDICATION_CREATED, resource="medication", resource_id=medication.pk)
    return medication


@transaction.atomic
def update_medication(*, actor, medication, **validated_data):
    if not can_access_profile(actor=actor, profile=medication.profile, scope=WRITE_SCOPE):
        raise PermissionDenied("Explicit medications.write access is required.")
    for field, value in validated_data.items():
        setattr(medication, field, value)
    medication.full_clean(exclude=["profile", "recorded_by"])
    medication.save(update_fields=[*validated_data.keys(), "updated_at"])
    _audit(actor=actor, profile=medication.profile, action=HealthAccessAuditEvent.Action.MEDICATION_UPDATED, resource="medication", resource_id=medication.pk)
    return medication


@transaction.atomic
def record_medication_read(*, actor, medication):
    _audit(actor=actor, profile=medication.profile, action=HealthAccessAuditEvent.Action.MEDICATION_READ, resource="medication", resource_id=medication.pk)


def get_medication_for_profile(*, actor, profile, medication_id, scope=READ_SCOPE):
    if not can_access_profile(actor=actor, profile=profile, scope=scope):
        raise NotFound("Health profile is not available.")
    medication = Medication.objects.filter(pk=medication_id, profile=profile, deleted_at__isnull=True).first()
    if medication is None:
        raise NotFound("Medication is not available.")
    return medication


def get_medication_dose_logs(*, actor, medication):
    if not can_access_profile(actor=actor, profile=medication.profile, scope=READ_SCOPE):
        raise NotFound("Health profile is not available.")
    return MedicationDoseLog.objects.filter(medication=medication, deleted_at__isnull=True).select_related("recorded_by")


@transaction.atomic
def create_medication_dose_log(*, actor, medication, **validated_data):
    if not can_access_profile(actor=actor, profile=medication.profile, scope=WRITE_SCOPE):
        raise PermissionDenied("Explicit medications.write access is required.")
    if medication.status != Medication.Status.ACTIVE:
        raise DjangoValidationError({"medication": "Pencatatan dosis hanya tersedia untuk obat aktif."})
    dose = MedicationDoseLog(medication=medication, recorded_by=actor, **validated_data)
    dose.full_clean(exclude=["medication", "recorded_by"])
    try:
        dose.save()
    except IntegrityError:
        raise DjangoValidationError({"scheduled_for": "Catatan untuk jadwal dosis ini sudah ada."})
    _audit(actor=actor, profile=medication.profile, action=HealthAccessAuditEvent.Action.DOSE_LOGGED, resource="medication_dose", resource_id=dose.pk)
    return dose


@transaction.atomic
def record_medication_dose_read(*, actor, dose):
    _audit(actor=actor, profile=dose.medication.profile, action=HealthAccessAuditEvent.Action.DOSE_READ, resource="medication_dose", resource_id=dose.pk)
