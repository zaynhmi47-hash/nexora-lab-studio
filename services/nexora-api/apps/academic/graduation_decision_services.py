from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.organizations.models import Membership

from apps.academic.graduation_services import build_student_graduation_readiness
from apps.academic.models import AcademicCohort, AcademicGraduationDecision, AcademicYudisiumSession


@transaction.atomic
def record_graduation_decision(
    *, organization, membership, decided_by, decision, reference_number, reason, yudisium_session=None,
):
    membership = Membership.objects.select_for_update().get(
        pk=membership.pk, organization=organization, status=Membership.Status.ACTIVE,
    )
    readiness = build_student_graduation_readiness(
        organization=organization, membership=membership,
    )
    cohort_id = readiness["cohort"]["id"]
    cohort = AcademicCohort.objects.get(pk=cohort_id, organization=organization)
    if decision == AcademicGraduationDecision.Decision.APPROVED and (
        yudisium_session is None
        or yudisium_session.organization_id != organization.pk
        or yudisium_session.cohort_id != cohort.pk
        or yudisium_session.status != AcademicYudisiumSession.Status.COMPLETED
    ):
        raise ValidationError({
            "yudisium_session": "Keputusan disetujui memerlukan sidang yudisium selesai pada angkatan mahasiswa."
        })
    if decision == AcademicGraduationDecision.Decision.APPROVED and (
        readiness["status"] != "ready_for_institutional_review"
    ):
        raise ValidationError({
            "decision": "Mahasiswa belum memenuhi seluruh pemeriksaan akademik yang dikonfigurasi."
        })
    latest = AcademicGraduationDecision.objects.filter(
        organization=organization, membership=membership, cohort=cohort,
        deleted_at__isnull=True,
    ).order_by("-version").first()
    version = (latest.version if latest else 0) + 1
    record = AcademicGraduationDecision(
        organization=organization,
        membership=membership,
        cohort=cohort,
        yudisium_session=yudisium_session,
        version=version,
        decision=decision,
        reference_number=reference_number.strip(),
        reason=reason.strip(),
        readiness_snapshot=readiness,
        decided_at=timezone.now(),
        decided_by=decided_by,
    )
    record.full_clean()
    record.save()
    return record
