from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import AuditableBaseModel


class AcademicCurriculumVersion(AuditableBaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        RETIRED = "retired", "Retired"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE,
        related_name="academic_curriculum_versions",
    )
    program = models.ForeignKey(
        "academic.AcademicProgram", on_delete=models.PROTECT,
        related_name="curriculum_versions",
    )
    code = models.CharField(max_length=32)
    title = models.CharField(max_length=120)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="created_academic_curriculum_versions",
    )
    published_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT, null=True, blank=True,
        related_name="published_academic_curriculum_versions",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "academic_curriculum_versions"
        ordering = ("program__code", "-created_at", "code")
        constraints = [
            models.UniqueConstraint(
                fields=("program", "code"),
                condition=models.Q(deleted_at__isnull=True),
                name="acad_curriculum_version_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_until__isnull=True)
                | models.Q(effective_from__isnull=True)
                | models.Q(effective_until__gte=models.F("effective_from")),
                name="acad_curriculum_version_dates_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "program", "status"), name="acad_curr_version_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.organization_id and self.program_id and self.program.organization_id != self.organization_id:
            errors["program"] = "Program must belong to the same organization."
        if self.effective_from and self.effective_until and self.effective_until < self.effective_from:
            errors["effective_until"] = "Effective end date cannot precede the start date."
        if self.status == self.Status.DRAFT and (self.published_at or self.published_by_id or self.retired_at):
            errors["status"] = "Draft versions cannot contain publication or retirement metadata."
        if self.status == self.Status.PUBLISHED and (not self.published_at or not self.published_by_id):
            errors["status"] = "Published versions require publisher and publication timestamp."
        if self.status == self.Status.RETIRED and (not self.published_at or not self.published_by_id or not self.retired_at):
            errors["status"] = "Retired versions must retain publication history and retirement timestamp."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values("status").first()
            if previous and previous["status"] in {self.Status.PUBLISHED, self.Status.RETIRED}:
                protected = {"program_id", "code", "title", "effective_from", "effective_until", "notes", "created_by_id"}
                update_fields = kwargs.get("update_fields")
                if update_fields is None or protected.intersection(update_fields):
                    raise ValidationError("Published curriculum metadata is immutable.")
                if previous["status"] == self.Status.RETIRED:
                    raise ValidationError("Retired curriculum versions are immutable.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.program.code}:{self.code}"
