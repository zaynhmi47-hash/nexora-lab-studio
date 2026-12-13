from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class AcademicGradeScale(AuditableBaseModel):
    class RepeatAttemptPolicy(models.TextChoices):
        LATEST = "latest", "Latest attempt"
        HIGHEST = "highest", "Highest score"
        ALL = "all", "Count every attempt"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE,
        related_name="academic_grade_scales",
    )
    program = models.ForeignKey(
        "academic.AcademicProgram", on_delete=models.PROTECT,
        related_name="grade_scales",
    )
    title = models.CharField(max_length=120)
    version = models.PositiveSmallIntegerField(default=1)
    minimum_score = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    maximum_score = models.DecimalField(max_digits=7, decimal_places=2, default=100)
    repeat_attempt_policy = models.CharField(
        max_length=12, choices=RepeatAttemptPolicy.choices,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "academic_grade_scales"
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "program", "version"),
                condition=Q(deleted_at__isnull=True),
                name="acad_grade_scale_version_unique",
            ),
            models.UniqueConstraint(
                fields=("organization", "program"),
                condition=Q(deleted_at__isnull=True, is_active=True),
                name="acad_grade_scale_active_unique",
            ),
            models.CheckConstraint(
                condition=Q(maximum_score__gt=models.F("minimum_score")),
                name="acad_grade_scale_score_range",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "program", "is_active"), name="acad_grade_scale_active_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.program_id and self.program.organization_id != self.organization_id:
            errors["program"] = "Program must belong to the grade scale organization."
        if self.maximum_score is not None and self.minimum_score is not None:
            if self.maximum_score <= self.minimum_score:
                errors["maximum_score"] = "Maximum score must be greater than minimum score."
        if errors:
            raise ValidationError(errors)


class AcademicGradeScaleBand(AuditableBaseModel):
    scale = models.ForeignKey(
        AcademicGradeScale, on_delete=models.CASCADE, related_name="bands",
    )
    minimum_score = models.DecimalField(max_digits=7, decimal_places=2)
    maximum_score = models.DecimalField(max_digits=7, decimal_places=2)
    grade_letter = models.CharField(max_length=5)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2)
    is_passing = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "academic_grade_scale_bands"
        ordering = ("position", "minimum_score")
        constraints = [
            models.UniqueConstraint(
                fields=("scale", "grade_letter"),
                condition=Q(deleted_at__isnull=True),
                name="acad_grade_scale_letter_unique",
            ),
            models.CheckConstraint(
                condition=Q(maximum_score__gte=models.F("minimum_score")),
                name="acad_grade_scale_band_range",
            ),
            models.CheckConstraint(
                condition=Q(grade_point__gte=0),
                name="acad_grade_scale_point_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.minimum_score is not None and self.maximum_score is not None:
            if self.minimum_score > self.maximum_score:
                raise ValidationError({"maximum_score": "Maximum score must not be below minimum score."})
        if self.scale_id and (
            self.minimum_score < self.scale.minimum_score
            or self.maximum_score > self.scale.maximum_score
        ):
            raise ValidationError({"minimum_score": "Band must stay within the parent scale score range."})
