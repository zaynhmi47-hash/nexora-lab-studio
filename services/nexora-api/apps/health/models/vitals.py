from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class VitalMeasurement(AuditableBaseModel):
    """A timestamped measurement with explicit unit and provenance."""

    class Metric(models.TextChoices):
        BLOOD_PRESSURE = "blood_pressure", "Blood pressure"
        HEART_RATE = "heart_rate", "Heart rate"
        BODY_TEMPERATURE = "body_temperature", "Body temperature"
        BODY_WEIGHT = "body_weight", "Body weight"
        HEIGHT = "height", "Height"
        BLOOD_GLUCOSE = "blood_glucose", "Blood glucose"
        OXYGEN_SATURATION = "oxygen_saturation", "Oxygen saturation"

    class SourceType(models.TextChoices):
        SELF_REPORTED = "self_reported", "Self reported"
        DEVICE = "device", "Consumer device"
        CLINICIAN = "clinician", "Clinician"
        IMPORTED = "imported", "Imported"

    profile = models.ForeignKey("health.HealthProfile", on_delete=models.PROTECT, related_name="vital_measurements")
    metric = models.CharField(max_length=24, choices=Metric.choices)
    value = models.DecimalField(max_digits=9, decimal_places=2)
    secondary_value = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=24)
    measured_at = models.DateTimeField()
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    source_label = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="vital_measurements_created")

    class Meta:
        db_table = "health_vital_measurements"
        ordering = ("-measured_at", "-created_at")
        indexes = [
            models.Index(fields=("profile", "metric", "measured_at"), name="health_vital_profile_metric_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(value__gte=0), name="health_vital_value_nonnegative"),
            models.CheckConstraint(
                condition=(Q(metric="blood_pressure", secondary_value__isnull=False) | (~Q(metric="blood_pressure") & Q(secondary_value__isnull=True))),
                name="health_vital_bp_secondary_value",
            ),
        ]

    def clean(self):
        super().clean()
        if self.metric == self.Metric.BLOOD_PRESSURE and self.secondary_value is None:
            raise ValidationError({"secondary_value": "Diastolic value is required for blood pressure."})
        if self.metric != self.Metric.BLOOD_PRESSURE and self.secondary_value is not None:
            raise ValidationError({"secondary_value": "Only blood pressure accepts a secondary value."})

    def __str__(self):
        return f"{self.metric}: {self.value} {self.unit}"
