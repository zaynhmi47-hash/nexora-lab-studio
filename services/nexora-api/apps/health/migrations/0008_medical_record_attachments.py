import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0007_medications"),
        ("identity", "0003_login_verified_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="MedicalRecordAttachment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("original_filename", models.CharField(max_length=180)),
                ("content_type", models.CharField(max_length=80)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("checksum_sha256", models.CharField(max_length=64)),
                ("storage_namespace", models.CharField(default="health-private", max_length=64)),
                ("storage_key", models.CharField(max_length=512, unique=True)),
                ("scan_status", models.CharField(choices=[("pending", "Pending scan"), ("clean", "Clean"), ("quarantined", "Quarantined")], db_index=True, default="pending", max_length=16)),
                ("scanned_at", models.DateTimeField(blank=True, null=True)),
                ("scanner_name", models.CharField(blank=True, max_length=80)),
                ("scan_result_code", models.CharField(blank=True, max_length=80)),
                ("profile", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="medical_attachments", to="health.healthprofile")),
                ("record", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attachments", to="health.medicalrecord")),
                ("uploaded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="health_attachments_uploaded", to="identity.nexorauser")),
            ],
            options={"db_table": "health_medical_record_attachments", "ordering": ("-created_at",)},
        ),
        migrations.AddIndex(
            model_name="medicalrecordattachment",
            index=models.Index(fields=["profile", "record", "scan_status"], name="health_attach_record_scan_idx"),
        ),
        migrations.AddConstraint(
            model_name="medicalrecordattachment",
            constraint=models.CheckConstraint(condition=models.Q(("size_bytes__gt", 0)), name="health_attach_size_positive"),
        ),
    ]
