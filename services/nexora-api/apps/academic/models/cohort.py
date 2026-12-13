from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import AuditableBaseModel


class AcademicCohort(AuditableBaseModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE,
        related_name="academic_cohorts",
    )
    program = models.ForeignKey(
        "academic.AcademicProgram", on_delete=models.PROTECT,
        related_name="cohorts",
    )
    curriculum_version = models.ForeignKey(
        "academic.AcademicCurriculumVersion", on_delete=models.PROTECT,
        related_name="cohorts",
    )
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=120, blank=True)
    admission_year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2000), MaxValueValidator(2200)],
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "academic_cohorts"
        ordering = ("-admission_year", "program__code", "code")
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "program", "admission_year"),
                condition=models.Q(deleted_at__isnull=True),
                name="academic_cohort_program_year_unique",
            ),
            models.UniqueConstraint(
                fields=("organization", "code"),
                condition=models.Q(deleted_at__isnull=True),
                name="academic_cohort_org_code_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "program", "admission_year"), name="acad_cohort_lookup_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.program_id and self.organization_id and self.program.organization_id != self.organization_id:
            errors["program"] = "Program harus berasal dari organisasi yang sama."
        if self.curriculum_version_id:
            version = self.curriculum_version
            if version.organization_id != self.organization_id or version.program_id != self.program_id:
                errors["curriculum_version"] = "Kurikulum harus berasal dari organisasi dan program yang sama."
            if version.status != "published":
                errors["curriculum_version"] = "Angkatan hanya dapat menggunakan kurikulum yang sudah dipublikasikan."
            if version.effective_from and version.effective_from.year > self.admission_year:
                errors["curriculum_version"] = "Kurikulum belum berlaku pada tahun masuk angkatan."
            if version.effective_until and version.effective_until.year < self.admission_year:
                errors["curriculum_version"] = "Masa berlaku kurikulum tidak mencakup tahun masuk angkatan."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.program.code}:{self.admission_year}"
