import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0012_nexverse_processing_job_claim_token"),
    ]

    operations = [
        migrations.CreateModel(
            name="NexverseManuscriptExtractionJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("queued", "Queued"), ("processing", "Processing"), ("completed", "Completed"), ("failed", "Failed")], db_index=True, default="queued", max_length=16)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("available_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("locked_at", models.DateTimeField(blank=True, null=True)),
                ("claim_token", models.UUIDField(blank=True, editable=False, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("result_storage_key", models.CharField(blank=True, max_length=512)),
                ("result_bytes", models.PositiveBigIntegerField(default=0)),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("session", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="manuscript_extraction_job", to="nexverse.nexverseuploadsession")),
            ],
            options={"db_table": "nexverse_manuscript_extraction_jobs"},
        ),
        migrations.AddIndex(
            model_name="nexversemanuscriptextractionjob",
            index=models.Index(fields=["status", "available_at"], name="nex_manuscript_queue_idx"),
        ),
    ]
