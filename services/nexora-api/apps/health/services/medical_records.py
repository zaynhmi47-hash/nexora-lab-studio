from django.db import transaction
from django.db.models import Max
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.context import get_request_context
from apps.health.models import HealthAccessAuditEvent, HealthProfile, MedicalRecord, MedicalRecordRevision
from apps.health.services.access import can_access_profile


RECORD_READ_SCOPE = "records.read"
RECORD_WRITE_SCOPE = "records.write"
AUDIT_POLICY_VERSION = "health-record-policy-v1"


def _audit(*, actor, profile, action, record):
    context = get_request_context()
    HealthAccessAuditEvent.objects.create(
        profile=profile,
        actor=actor,
        subject=profile.owner,
        grantee=actor,
        action=action,
        purpose="medical_record_management",
        scopes=[RECORD_READ_SCOPE if action == HealthAccessAuditEvent.Action.RECORD_READ else RECORD_WRITE_SCOPE],
        policy_version=AUDIT_POLICY_VERSION,
        correlation_id=context.correlation_id or "",
        details={"resource": "medical_record", "resource_id": str(record.pk)},
    )


def get_accessible_record(*, actor, profile_id, record_id, scope=RECORD_READ_SCOPE):
    record = MedicalRecord.objects.select_related("profile", "recorded_by").filter(
        pk=record_id,
        profile_id=profile_id,
        deleted_at__isnull=True,
        profile__deleted_at__isnull=True,
        profile__status=HealthProfile.Status.ACTIVE,
    ).first()
    if record is None or not can_access_profile(actor=actor, profile=record.profile, scope=scope):
        raise NotFound("Medical record is not available.")
    return record


def get_accessible_records(*, actor, profile):
    if not can_access_profile(actor=actor, profile=profile, scope=RECORD_READ_SCOPE):
        raise NotFound("Health profile is not available.")
    return MedicalRecord.objects.filter(profile=profile, deleted_at__isnull=True).select_related(
        "recorded_by",
    ).order_by("-occurred_at", "-created_at")


@transaction.atomic
def create_medical_record(*, actor, profile, **validated_data):
    if not can_access_profile(actor=actor, profile=profile, scope=RECORD_WRITE_SCOPE):
        raise PermissionDenied("Explicit records.write access is required.")
    record = MedicalRecord.objects.create(profile=profile, recorded_by=actor, **validated_data)
    _audit(actor=actor, profile=profile, action=HealthAccessAuditEvent.Action.RECORD_CREATED, record=record)
    return record


@transaction.atomic
def update_medical_record(*, actor, record, changes):
    locked_record = MedicalRecord.objects.select_for_update().select_related("profile").get(pk=record.pk)
    if not can_access_profile(actor=actor, profile=locked_record.profile, scope=RECORD_WRITE_SCOPE):
        raise PermissionDenied("Explicit records.write access is required.")

    revision_number = (MedicalRecordRevision.objects.filter(record=locked_record).aggregate(
        latest=Max("revision_number"),
    )["latest"] or 0) + 1
    snapshot = {
        "recordType": locked_record.record_type,
        "title": locked_record.title,
        "description": locked_record.description,
        "occurredAt": locked_record.occurred_at.isoformat(),
        "sourceType": locked_record.source_type,
        "sourceName": locked_record.source_name,
        "facilityName": locked_record.facility_name,
        "clinicianName": locked_record.clinician_name,
        "verificationStatus": locked_record.verification_status,
        "recordedById": str(locked_record.recorded_by_id),
        "updatedAt": locked_record.updated_at.isoformat(),
    }
    change_reason = changes.pop("change_reason", "")
    MedicalRecordRevision.objects.create(
        record=locked_record,
        revision_number=revision_number,
        snapshot=snapshot,
        change_reason=change_reason,
        changed_by=actor,
    )
    for field, value in changes.items():
        setattr(locked_record, field, value)
    locked_record.save(update_fields=[*changes.keys(), "updated_at"])
    _audit(actor=actor, profile=locked_record.profile, action=HealthAccessAuditEvent.Action.RECORD_UPDATED, record=locked_record)
    return locked_record


def get_medical_record_revisions(*, actor, record):
    if not can_access_profile(actor=actor, profile=record.profile, scope=RECORD_READ_SCOPE):
        raise NotFound("Medical record is not available.")
    return MedicalRecordRevision.objects.filter(record=record).select_related("changed_by")


@transaction.atomic
def record_medical_record_read(*, actor, record):
    _audit(actor=actor, profile=record.profile, action=HealthAccessAuditEvent.Action.RECORD_READ, record=record)
