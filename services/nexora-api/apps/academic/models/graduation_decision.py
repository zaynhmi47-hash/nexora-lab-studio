from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import AuditableBaseModel


class AcademicGraduationDecision(AuditableBaseModel):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT,
        related_name="academic_graduation_decisions",
    )
    membership = models.ForeignKey(
        "organizations.Membership", on_delete=models.PROTECT,
        related_name="academic_graduation_decisions",
    )
    cohort = models.ForeignKey(
        "academic.AcademicCohort", on_delete=models.PROTECT,
        related_name="graduation_decisions",
    )
    yudisium_session = models.ForeignKey(
        "academic.AcademicYudisiumSession", on_delete=models.PROTECT,
        null=True, blank=True, related_name="graduation_decisions",
    )
    version = models.PositiveSmallIntegerField()
    decision = models.CharField(max_length=12, choices=Decision.choices)
    reference_number = models.CharField(max_length=80)
    reason = models.TextField()
    readiness_snapshot = models.JSONField()
    decided_at = models.DateTimeField()
    decided_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="academic_graduation_decisions",
    )

    class Meta:
        db_table = "academic_graduation_decisions"
        ordering = ("-version",)
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "membership", "cohort", "version"),
                condition=models.Q(deleted_at__isnull=True),
                name="acad_grad_decision_version_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "membership", "cohort", "-version"), name="acad_grad_dec_member_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.membership_id and self.membership.organization_id != self.organization_id:
            errors["membership"] = "Student membership must belong to the issuing organization."
        if self.cohort_id and self.cohort.organization_id != self.organization_id:
            errors["cohort"] = "Cohort must belong to the issuing organization."
        if self.yudisium_session_id:
            if self.yudisium_session.organization_id != self.organization_id:
                errors["yudisium_session"] = "Sidang harus berasal dari institusi yang sama."
            if self.yudisium_session.cohort_id != self.cohort_id:
                errors["yudisium_session"] = "Sidang harus berasal dari angkatan mahasiswa yang sama."
        if self.decision == self.Decision.APPROVED and (
            not self.yudisium_session_id
            or self.yudisium_session.status != "completed"
        ):
            errors["yudisium_session"] = "Keputusan disetujui memerlukan sidang yudisium yang selesai dan memenuhi kuorum."
        if self.decision == self.Decision.APPROVED and (
            self.readiness_snapshot.get("status") != "ready_for_institutional_review"
        ):
            errors["decision"] = "Approval requires a ready academic eligibility snapshot."
        if not self.reference_number.strip():
            errors["reference_number"] = "Institutional decision reference is required."
        if not self.reason.strip():
            errors["reason"] = "Decision rationale is required."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            previous = type(self).objects.get(pk=self.pk)
            immutable = (
                "organization_id", "membership_id", "cohort_id", "version", "decision",
                "reference_number", "reason", "readiness_snapshot", "decided_at", "decided_by_id", "yudisium_session_id",
            )
            if any(getattr(previous, field) != getattr(self, field) for field in immutable):
                raise RuntimeError("Graduation decisions are immutable audit records.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Graduation decisions are retained as audit records.")

    def soft_delete(self):
        raise RuntimeError("Graduation decisions cannot be archived or deleted.")
