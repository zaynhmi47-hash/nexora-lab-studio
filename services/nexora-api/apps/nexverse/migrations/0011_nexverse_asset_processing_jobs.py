import uuid

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0010_nexverse_asset_processing"),
    ]

    operations = [
        migrations.CreateModel(
            name="NexverseAssetProcessingJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("queued", "Queued"), ("processing", "Processing"), ("completed", "Completed"), ("failed", "Failed")], db_index=True, default="queued", max_length=16)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("available_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("locked_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("session", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="processing_job", to="nexverse.nexverseuploadsession")),
            ],
            options={"db_table": "nexverse_asset_processing_jobs"},
        ),
        migrations.RunPython(
            code=lambda apps, schema_editor: [
                apps.get_model("nexverse", "NexverseAssetProcessingJob").objects.get_or_create(
                    session_id=session.pk,
                    defaults={"status": "queued"},
                )
                for session in apps.get_model("nexverse", "NexverseUploadSession").objects.filter(
                    status="processing",
                    deleted_at__isnull=True,
                ).iterator()
            ],
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AddIndex(
            model_name="nexverseassetprocessingjob",
            index=models.Index(fields=["status", "available_at"], name="nex_asset_job_queue_idx"),
        ),
    ]
