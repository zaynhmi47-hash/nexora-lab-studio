from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class AcademicYudisiumSession(AuditableBaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT,
        related_name="academic_yudisium_sessions",
    )
    cohort = models.ForeignKey(
        "academic.AcademicCohort", on_delete=models.PROTECT,
        related_name="yudisium_sessions",
    )
    title = models.CharField(max_length=160)
    scheduled_at = models.DateTimeField()
    location = models.CharField(max_length=180, blank=True)
    meeting_url = models.URLField(max_length=500, blank=True)
    quorum_required = models.PositiveSmallIntegerField(default=3)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    minutes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="created_academic_yudisium_sessions",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT, null=True, blank=True,
        related_name="completed_academic_yudisium_sessions",
    )

    class Meta:
        db_table = "academic_yudisium_sessions"
        ordering = ("-scheduled_at",)
        indexes = [
            models.Index(fields=("organization", "cohort", "status"), name="acad_yudisium_cohort_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.cohort_id and self.organization_id != self.cohort.organization_id:
            errors["cohort"] = "Angkatan harus berasal dari institusi yang sama."
        if self.quorum_required < 1:
            errors["quorum_required"] = "Kuorum minimal satu anggota panitia."
        if self.status == self.Status.COMPLETED:
            if not self.minutes.strip():
                errors["minutes"] = "Berita acara wajib diisi sebelum sidang diselesaikan."
            present = self.committee_members.filter(attendance="present", deleted_at__isnull=True).count() if self.pk else 0
            chair_present = self.committee_members.filter(role="chair", attendance="present", deleted_at__isnull=True).exists() if self.pk else False
            if present < self.quorum_required:
                errors["quorum_required"] = "Jumlah kehadiran belum memenuhi kuorum."
            if not chair_present:
                errors["status"] = "Ketua panitia harus hadir untuk menyelesaikan sidang."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values("status").first()
            if previous and previous["status"] in {self.Status.COMPLETED, self.Status.CANCELLED}:
                raise RuntimeError("Completed or cancelled yudisium sessions are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Yudisium sessions are retained as audit records.")

    def soft_delete(self):
        raise RuntimeError("Yudisium sessions cannot be archived or deleted.")


class AcademicYudisiumCommitteeMember(AuditableBaseModel):
    class Role(models.TextChoices):
        CHAIR = "chair", "Chair"
        SECRETARY = "secretary", "Secretary"
        MEMBER = "member", "Committee member"

    class Attendance(models.TextChoices):
        PENDING = "pending", "Pending"
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT,
        related_name="academic_yudisium_committee_members",
    )
    session = models.ForeignKey(
        AcademicYudisiumSession, on_delete=models.PROTECT,
        related_name="committee_members",
    )
    membership = models.ForeignKey(
        "organizations.Membership", on_delete=models.PROTECT,
        related_name="academic_yudisium_committee_assignments",
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.MEMBER)
    attendance = models.CharField(max_length=12, choices=Attendance.choices, default=Attendance.PENDING)
    attendance_note = models.CharField(max_length=240, blank=True)
    added_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT,
        related_name="academic_yudisium_committee_additions",
    )
    attendance_updated_by = models.ForeignKey(
        "identity.NexoraUser", on_delete=models.PROTECT, null=True, blank=True,
        related_name="academic_yudisium_attendance_updates",
    )
    attendance_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "academic_yudisium_committee_members"
        ordering = ("role", "membership_id")
        constraints = [
            models.UniqueConstraint(
                fields=("session", "membership"),
                condition=Q(deleted_at__isnull=True),
                name="acad_yudisium_member_unique",
            ),
            models.UniqueConstraint(
                fields=("session",),
                condition=Q(role="chair", deleted_at__isnull=True),
                name="acad_yudisium_chair_unique",
            ),
            models.UniqueConstraint(
                fields=("session",),
                condition=Q(role="secretary", deleted_at__isnull=True),
                name="acad_yudisium_secretary_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "session", "attendance"), name="acad_yudisium_attend_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.session_id and self.organization_id != self.session.organization_id:
            errors["session"] = "Sidang harus berasal dari institusi yang sama."
        if self.membership_id and self.organization_id != self.membership.organization_id:
            errors["membership"] = "Anggota panitia harus berasal dari institusi yang sama."
        if self.membership_id and self.membership.status != "active":
            errors["membership"] = "Hanya anggota institusi aktif yang dapat menjadi panitia."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).select_related("session").first()
            if previous and previous.session.status in {
                AcademicYudisiumSession.Status.COMPLETED,
                AcademicYudisiumSession.Status.CANCELLED,
            }:
                raise RuntimeError("Committee attendance is immutable after the session is closed.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Yudisium committee records are retained as audit records.")

    def soft_delete(self):
        raise RuntimeError("Yudisium committee records cannot be archived or deleted.")
