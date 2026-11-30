from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("health", "0012_attachment_scan_retry_backoff")]

    operations = [
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="storage_deleted_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="storage_delete_attempts",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="storage_delete_last_error",
            field=models.CharField(blank=True, max_length=240),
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
                    ("attachment.uploaded", "Medical attachment uploaded"),
                    ("attachment.listed", "Medical attachment metadata listed"),
                    ("attachment.read", "Medical attachment downloaded"),
                    ("attachment.scan_clean", "Medical attachment scan clean"),
                    ("attachment.quarantined", "Medical attachment quarantined"),
                    ("attachment.deleted", "Medical attachment deletion requested"),
                ],
                max_length=24,
            ),
        ),
    ]
