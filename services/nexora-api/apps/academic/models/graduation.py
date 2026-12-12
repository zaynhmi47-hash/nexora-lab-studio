from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import AuditableBaseModel


class AcademicGraduationPolicy(AuditableBaseModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE,
        related_name="academic_graduation_policies",
    )
    cohort = models.OneToOneField(
        "academic.AcademicCohort", on_delete=models.CASCADE,
        related_name="graduation_policy",
    )
    minimum_total_credit_units = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)],
    )
    minimum_elective_credit_units = models.PositiveSmallIntegerField(default=0)
    require_all_required_courses = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "academic_graduation_policies"
        indexes = [
            models.Index(fields=("organization", "is_active"), name="acad_grad_policy_org_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.cohort_id and self.organization_id != self.cohort.organization_id:
            errors["cohort"] = "Angkatan harus berasal dari institusi yang sama."
        if self.minimum_elective_credit_units > self.minimum_total_credit_units:
            errors["minimum_elective_credit_units"] = "Minimum SKS pilihan tidak boleh melebihi minimum total SKS."
        if errors:
            raise ValidationError(errors)
