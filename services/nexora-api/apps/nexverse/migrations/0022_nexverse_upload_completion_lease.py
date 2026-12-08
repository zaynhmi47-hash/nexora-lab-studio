import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0021_nexverse_upload_expected_sha256"),
    ]

    operations = [
        migrations.AlterField(
            model_name="nexverseuploadsession",
            name="status",
            field=models.CharField(
                choices=[
                    ("created", "Created"),
                    ("verifying", "Verifying upload"),
                    ("uploaded", "Uploaded"),
                    ("expired", "Expired"),
                    ("rejected", "Rejected"),
                    ("processing", "Processing"),
                    ("ready", "Ready"),
                    ("failed", "Processing failed"),
                ],
                db_index=True,
                default="created",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="completion_verification_token",
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="completion_verification_started_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
