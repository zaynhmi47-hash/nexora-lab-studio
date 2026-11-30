from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0013_attachment_deletion_lifecycle"),
    ]

    operations = [
        migrations.AlterField(
            model_name="healthaccessauditevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("access.granted", "Access granted"),
                    ("access.revoked", "Access revoked"),
                    ("access.listed", "Access grants listed"),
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
                    ("attachment.deleted", "Medical attachment deletion requested"),
                    ("attachment.listed", "Medical attachment metadata listed"),
                    ("attachment.read", "Medical attachment downloaded"),
                    ("attachment.scan_clean", "Medical attachment scan clean"),
                    ("attachment.quarantined", "Medical attachment quarantined"),
                ],
                max_length=24,
            ),
        ),
    ]
