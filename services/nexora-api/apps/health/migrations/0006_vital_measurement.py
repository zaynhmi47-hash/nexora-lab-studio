import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0005_medical_record"),
        ("identity", "0003_login_verified_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="VitalMeasurement",
            fields=[
                ("id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("metric", models.CharField(choices=[("blood_pressure", "Blood pressure"), ("heart_rate", "Heart rate"), ("body_temperature", "Body temperature"), ("body_weight", "Body weight"), ("height", "Height"), ("blood_glucose", "Blood glucose"), ("oxygen_saturation", "Oxygen saturation")], max_length=24)),
                ("value", models.DecimalField(decimal_places=2, max_digits=9)),
                ("secondary_value", models.DecimalField(blank=True, decimal_places=2, max_digits=9, null=True)),
                ("unit", models.CharField(max_length=24)),
                ("measured_at", models.DateTimeField()),
                ("source_type", models.CharField(choices=[("self_reported", "Self reported"), ("device", "Consumer device"), ("clinician", "Clinician"), ("imported", "Imported")], max_length=20)),
                ("source_label", models.CharField(blank=True, max_length=120)),
                ("notes", models.CharField(blank=True, max_length=500)),
                ("profile", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="vital_measurements", to="health.healthprofile")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="vital_measurements_created", to="identity.nexorauser")),
            ],
            options={"db_table": "health_vital_measurements", "ordering": ("-measured_at", "-created_at")},
        ),
        migrations.AddIndex(
            model_name="vitalmeasurement",
            index=models.Index(fields=["profile", "metric", "measured_at"], name="health_vital_prof_metric_idx"),
        ),
        migrations.AddConstraint(
            model_name="vitalmeasurement",
            constraint=models.CheckConstraint(condition=models.Q(("value__gte", 0)), name="health_vital_value_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="vitalmeasurement",
            constraint=models.CheckConstraint(
                condition=(models.Q(("metric", "blood_pressure"), ("secondary_value__isnull", False)) | (~models.Q(("metric", "blood_pressure")) & models.Q(("secondary_value__isnull", True)))),
                name="health_vital_bp_secondary_value",
            ),
        ),
        migrations.AlterField(
            model_name="healthaccessauditevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("access.granted", "Access granted"),
                    ("access.revoked", "Access revoked"),
                    ("profile.read", "Profile read"),
                    ("profile.created", "Profile created"),
                    ("record.read", "Medical record read"),
                    ("record.created", "Medical record created"),
                    ("record.updated", "Medical record updated"),
                    ("vital.read", "Vital measurement read"),
                    ("vital.created", "Vital measurement created"),
                ],
                max_length=24,
            ),
        ),
    ]
