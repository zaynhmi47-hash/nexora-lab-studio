from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import AuditableBaseModel


class AcademicGraduationRequirement(AuditableBaseModel):
    class RequirementType(models.TextChoices):
        THESIS = "thesis", "Thesis / final project"
        STUDY_DURATION = "study_duration", "Study duration"
        FINANCE = "finance", "Financial clearance"
        LIBRARY = "library", "Library clearance"
        ADMINISTRATIVE = "administrative", "Administrative clearance"
        LABORATORY = "laboratory", "Laboratory clearance"
        OTHER = "other", "Other institutional requirement"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE,
        related_name="academic_graduation_requirements",
    )
    cohort = models.ForeignKey(
        "academic.AcademicCohort", on_delete=models.CASCADE,
        related_name="graduation_requirements",
    )
    key = models.SlugField(max_length=48)
    requirement_type = models.CharField(max_length=24, choices=RequirementType.choices)
    label = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_mandatory = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "academic_graduation_requirements"
        ordering = ("sort_order", "label")
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "cohort", "key"),
                condition=models.Q(deleted_at__isnull=True),
                name="acad_grad_req_cohort_key_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "cohort", "is_active"), name="acad_grad_req_cohort_idx"),
        ]

    def clean(self):
        super().clean()
        if self.cohort_id and self.organization_id != self.cohort.organization_id:
            raise ValidationError({"cohort": "Angkatan harus berasal dari institusi yang sama."})


class AcademicGraduationRequirementEvidence(AuditableBaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT,
        related_name="academic_graduation_requirement_evidence",
    )
    requirement = models.ForeignKey(
        AcademicGraduationRequirement, on_delete=models.PROTECT,
        related_name="evidence_records",
    )
    membership = models.ForeignKey(
        "organizations.Membership", on_delete=models.PROTECT,
        related_name="academic_graduation_requirement_evidence",
    )
    version = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    evidence_reference = models.CharField(max_length=500)
    storage_provider = models.CharField(max_length=24, blank=True, default="")
    evidence_filename = models.CharField(max_length=255, blank=True, default="")
    evidence_content_type = models.CharField(max_length=100, blank=True, default="")
    evidence_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    evidence_checksum = models.CharField(max_length=64, blank=True, default="")
    submission_note = models.TextField(blank=True)
    reviewer_note = models.TextField(blank=True)
    submitted_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="academic_graduation_evidence_submissions",
    )
    reviewed_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        null=True, blank=True, related_name="academic_graduation_evidence_reviews",
    )
    submitted_at = models.DateTimeField()
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "academic_graduation_requirement_evidence"
        ordering = ("-version",)
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "requirement", "membership", "version"),
                condition=models.Q(deleted_at__isnull=True),
                name="acad_grad_evidence_version_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "membership", "requirement", "-version"), name="acad_grad_evidence_latest_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.requirement_id and self.organization_id != self.requirement.organization_id:
            errors["requirement"] = "Persyaratan harus berasal dari institusi yang sama."
        if self.membership_id and self.organization_id != self.membership.organization_id:
            errors["membership"] = "Mahasiswa harus terdaftar pada institusi yang sama."
        if self.status == self.Status.PENDING and (self.reviewed_by_id or self.reviewed_at):
            errors["status"] = "Bukti pending tidak boleh memiliki data peninjauan."
        if self.status in (self.Status.VERIFIED, self.Status.REJECTED) and not (
            self.reviewed_by_id and self.reviewed_at
        ):
            errors["status"] = "Bukti yang ditinjau harus mencatat peninjau dan waktu."
        if not self.evidence_reference.strip():
            errors["evidence_reference"] = "Referensi bukti wajib diisi."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            previous = type(self).objects.get(pk=self.pk)
            immutable = (
                "organization_id", "requirement_id", "membership_id", "version",
                "status", "evidence_reference", "storage_provider", "evidence_filename",
                "evidence_content_type", "evidence_size_bytes", "evidence_checksum",
                "submission_note", "reviewer_note",
                "submitted_by_id", "reviewed_by_id", "submitted_at", "reviewed_at",
            )
            if any(getattr(previous, field) != getattr(self, field) for field in immutable):
                raise RuntimeError("Graduation evidence records are immutable audit records.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Graduation evidence records are retained as audit records.")

    def soft_delete(self):
        raise RuntimeError("Graduation evidence records cannot be archived or deleted.")
