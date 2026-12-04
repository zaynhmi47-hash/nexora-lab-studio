import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0006_vital_measurement"),
        ("identity", "0003_login_verified_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="Medication",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("name", models.CharField(max_length=160)),
                ("active_ingredient", models.CharField(blank=True, max_length=160)),
                ("dosage", models.CharField(max_length=80)),
                ("route", models.CharField(choices=[("oral", "Oral"), ("topical", "Topical"), ("inhaled", "Inhaled"), ("injection", "Injection"), ("other", "Other")], default="oral", max_length=16)),
                ("frequency", models.CharField(choices=[("daily", "Once daily"), ("twice_daily", "Twice daily"), ("three_times_daily", "Three times daily"), ("weekly", "Weekly"), ("as_needed", "As needed"), ("custom", "Custom schedule")], max_length=24)),
                ("schedule_times", models.JSONField(blank=True, default=list)),
                ("instructions", models.CharField(blank=True, max_length=500)),
                ("prescriber_name", models.CharField(blank=True, max_length=160)),
                ("start_date", models.DateField()),
                ("end_date", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("active", "Active"), ("paused", "Paused"), ("completed", "Completed"), ("discontinued", "Discontinued")], default="active", max_length=16)),
                ("source_type", models.CharField(choices=[("self_reported", "Self reported"), ("clinician", "Clinician"), ("imported", "Imported")], default="self_reported", max_length=20)),
                ("profile", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="medications", to="health.healthprofile")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="health_medications_created", to="identity.nexorauser")),
            ],
            options={"db_table": "health_medications", "ordering": ("status", "name", "-created_at")},
        ),
        migrations.AddIndex(
            model_name="medication",
            index=models.Index(fields=["profile", "status"], name="health_med_profile_status_idx"),
        ),
        migrations.AddConstraint(
            model_name="medication",
            constraint=models.CheckConstraint(condition=models.Q(("end_date__isnull", True), ("end_date__gte", models.F("start_date")), _connector="OR"), name="health_med_end_after_start"),
        ),
        migrations.CreateModel(
            name="MedicationDoseLog",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("scheduled_for", models.DateTimeField()),
                ("status", models.CharField(choices=[("taken", "Taken"), ("skipped", "Skipped")], max_length=12)),
                ("taken_at", models.DateTimeField(blank=True, null=True)),
                ("notes", models.CharField(blank=True, max_length=300)),
                ("medication", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="dose_logs", to="health.medication")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="health_medication_dose_logs_created", to="identity.nexorauser")),
            ],
            options={"db_table": "health_medication_dose_logs", "ordering": ("-scheduled_for", "-created_at")},
        ),
        migrations.AddConstraint(
            model_name="medicationdoselog",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("medication", "scheduled_for"), name="uq_health_dose_med_sched"),
        ),
        migrations.AddConstraint(
            model_name="medicationdoselog",
            constraint=models.CheckConstraint(
                condition=(models.Q(("status", "taken"), ("taken_at__isnull", False)) | models.Q(("status", "skipped"), ("taken_at__isnull", True))),
                name="health_dose_taken_timestamp",
            ),
        ),
        migrations.AddIndex(
            model_name="medicationdoselog",
            index=models.Index(fields=["medication", "scheduled_for"], name="health_dose_med_sched_idx"),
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
                    ("medication.read", "Medication read"),
                    ("medication.created", "Medication created"),
                    ("medication.updated", "Medication updated"),
                    ("dose.read", "Medication dose log read"),
                    ("dose.logged", "Medication dose logged"),
                ],
                max_length=24,
            ),
        ),
    ]
