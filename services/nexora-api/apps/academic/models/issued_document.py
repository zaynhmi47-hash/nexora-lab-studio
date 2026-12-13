import secrets

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import AuditableBaseModel


def generate_public_token():
    return secrets.token_urlsafe(32)


class AcademicIssuedDocument(AuditableBaseModel):
    class DocumentType(models.TextChoices):
        TRANSCRIPT = "transcript", "Official transcript"
        GRADUATION_CERTIFICATE = "graduation_certificate", "Institutional graduation certificate"
        STUDENT_STATUS_LETTER = "student_status_letter", "Student status letter"

    class Status(models.TextChoices):
        ISSUED = "issued", "Issued"
        REVOKED = "revoked", "Revoked"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT,
        related_name="academic_issued_documents",
    )
    membership = models.ForeignKey(
        "organizations.Membership", on_delete=models.PROTECT,
        related_name="academic_issued_documents",
    )
    document_type = models.CharField(max_length=24, choices=DocumentType.choices)
    serial_number = models.CharField(max_length=64)
    public_token = models.CharField(max_length=64, unique=True, default=generate_public_token)
    document_snapshot = models.JSONField()
    content_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ISSUED, db_index=True)
    issued_at = models.DateTimeField()
    issued_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="issued_academic_documents",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        "identity.NexoraUser", null=True, blank=True, on_delete=models.PROTECT,
        related_name="revoked_academic_documents",
    )
    revocation_reason = models.TextField(blank=True)

    class Meta:
        db_table = "academic_issued_documents"
        ordering = ("-issued_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "serial_number"),
                condition=models.Q(deleted_at__isnull=True),
                name="acad_issued_doc_serial_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="issued", revoked_at__isnull=True, revoked_by__isnull=True)
                    | models.Q(status="revoked", revoked_at__isnull=False, revoked_by__isnull=False)
                ),
                name="acad_issued_doc_revocation_state",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "membership", "issued_at"), name="acad_issued_doc_member_idx"),
            models.Index(fields=("status", "issued_at"), name="acad_issued_doc_status_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.membership_id and self.membership.organization_id != self.organization_id:
            errors["membership"] = "Document recipient must belong to the issuing organization."
        if self.status == self.Status.REVOKED and (
            not self.revoked_at or not self.revoked_by_id or not self.revocation_reason.strip()
        ):
            errors["status"] = "Revoked documents require timestamp, actor, and reason."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            previous = type(self).objects.get(pk=self.pk)
            immutable = (
                "organization_id", "membership_id", "document_type", "serial_number",
                "public_token", "document_snapshot", "content_hash", "issued_at", "issued_by_id",
            )
            if any(getattr(previous, field) != getattr(self, field) for field in immutable):
                raise RuntimeError("Issued academic document content and provenance are immutable.")
            if previous.status == self.Status.REVOKED and self.status != self.Status.REVOKED:
                raise RuntimeError("A revoked academic document cannot be reactivated.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Issued academic documents are retained as audit records.")

    def soft_delete(self):
        raise RuntimeError("Issued academic documents cannot be archived or deleted.")
