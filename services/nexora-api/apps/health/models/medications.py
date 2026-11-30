import re

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class Medication(AuditableBaseModel):
    class Route(models.TextChoices):
        ORAL = "oral", "Oral"
        TOPICAL = "topical", "Topical"
        INHALED = "inhaled", "Inhaled"
        INJECTION = "injection", "Injection"
        OTHER = "other", "Other"

    class Frequency(models.TextChoices):
        DAILY = "daily", "Once daily"
        TWICE_DAILY = "twice_daily", "Twice daily"
        THREE_TIMES_DAILY = "three_times_daily", "Three times daily"
        WEEKLY = "weekly", "Weekly"
        AS_NEEDED = "as_needed", "As needed"
        CUSTOM = "custom", "Custom schedule"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"
        DISCONTINUED = "discontinued", "Discontinued"

    class SourceType(models.TextChoices):
        SELF_REPORTED = "self_reported", "Self reported"
        CLINICIAN = "clinician", "Clinician"
        IMPORTED = "imported", "Imported"

    profile = models.ForeignKey("health.HealthProfile", on_delete=models.PROTECT, related_name="medications")
    name = models.CharField(max_length=160)
    active_ingredient = models.CharField(max_length=160, blank=True)
    dosage = models.CharField(max_length=80)
    route = models.CharField(max_length=16, choices=Route.choices, default=Route.ORAL)
    frequency = models.CharField(max_length=24, choices=Frequency.choices)
    schedule_times = models.JSONField(default=list, blank=True)
    days_of_week = models.JSONField(default=list, blank=True)
    instructions = models.CharField(max_length=500, blank=True)
    prescriber_name = models.CharField(max_length=160, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    source_type = models.CharField(max_length=20, choices=SourceType.choices, default=SourceType.SELF_REPORTED)
    recorded_by = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="health_medications_created")

    class Meta:
        db_table = "health_medications"
        ordering = ("status", "name", "-created_at")
        indexes = [
            models.Index(fields=("profile", "status"), name="health_med_profile_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(end_date__gte=models.F("start_date")), name="health_med_end_after_start"),
        ]

    def clean(self):
        super().clean()
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "Tanggal akhir tidak boleh sebelum tanggal mulai."})
        if not isinstance(self.schedule_times, list):
            raise ValidationError({"schedule_times": "Jadwal harus berupa daftar waktu."})
        if any(not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) for value in self.schedule_times):
            raise ValidationError({"schedule_times": "Gunakan format waktu 24 jam HH:MM."})
        if len(self.schedule_times) > 8 or len(set(self.schedule_times)) != len(self.schedule_times):
            raise ValidationError({"schedule_times": "Jadwal maksimal 8 waktu unik."})
        expected_times = {
            self.Frequency.DAILY: 1,
            self.Frequency.TWICE_DAILY: 2,
            self.Frequency.THREE_TIMES_DAILY: 3,
        }.get(self.frequency)
        if expected_times is not None and len(self.schedule_times) != expected_times:
            raise ValidationError({"schedule_times": f"Frekuensi ini memerlukan tepat {expected_times} waktu."})
        if self.frequency == self.Frequency.CUSTOM and not self.schedule_times:
            raise ValidationError({"schedule_times": "Jadwal waktu wajib untuk frekuensi khusus."})
        if not isinstance(self.days_of_week, list):
            raise ValidationError({"days_of_week": "Hari jadwal harus berupa daftar."})
        if any(type(value) is not int or value < 1 or value > 7 for value in self.days_of_week):
            raise ValidationError({"days_of_week": "Gunakan nomor hari ISO: Senin 1 sampai Minggu 7."})
        if len(set(self.days_of_week)) != len(self.days_of_week):
            raise ValidationError({"days_of_week": "Hari jadwal tidak boleh duplikat."})
        if self.frequency == self.Frequency.WEEKLY and not self.days_of_week:
            raise ValidationError({"days_of_week": "Pilih minimal satu hari untuk jadwal mingguan."})
        if self.frequency == self.Frequency.WEEKLY and not self.schedule_times:
            raise ValidationError({"schedule_times": "Pilih minimal satu waktu untuk jadwal mingguan."})
        if self.frequency != self.Frequency.WEEKLY and self.days_of_week:
            raise ValidationError({"days_of_week": "Hari khusus hanya berlaku untuk frekuensi mingguan."})

    def __str__(self):
        return f"{self.name} ({self.dosage})"


class MedicationDoseLog(AuditableBaseModel):
    class Status(models.TextChoices):
        TAKEN = "taken", "Taken"
        SKIPPED = "skipped", "Skipped"

    medication = models.ForeignKey(Medication, on_delete=models.PROTECT, related_name="dose_logs")
    scheduled_for = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices)
    taken_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    recorded_by = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="health_medication_dose_logs_created")

    class Meta:
        db_table = "health_medication_dose_logs"
        ordering = ("-scheduled_for", "-created_at")
        constraints = [
            models.UniqueConstraint(fields=("medication", "scheduled_for"), condition=Q(deleted_at__isnull=True), name="uq_health_dose_med_sched"),
            models.CheckConstraint(condition=Q(status="taken", taken_at__isnull=False) | Q(status="skipped", taken_at__isnull=True), name="health_dose_taken_timestamp"),
        ]
        indexes = [
            models.Index(fields=("medication", "scheduled_for"), name="health_dose_med_sched_idx"),
        ]

    def clean(self):
        super().clean()
        if self.status == self.Status.TAKEN and self.taken_at is None:
            raise ValidationError({"taken_at": "Waktu konsumsi wajib untuk status diminum."})
        if self.status == self.Status.SKIPPED and self.taken_at is not None:
            raise ValidationError({"taken_at": "Waktu konsumsi harus kosong jika dosis dilewati."})
