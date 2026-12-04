import uuid

import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0023_dating_push_delivery_outbox"),
    ]

    operations = [
        migrations.CreateModel(
            name="DatingMomentMediaCleanupJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("source_moment_id", models.UUIDField(db_index=True)),
                ("object_namespace", models.CharField(max_length=100)),
                ("object_key", models.CharField(max_length=512)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("processing", "Processing"), ("completed", "Completed"), ("failed", "Failed")], db_index=True, default="pending", max_length=16)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("available_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("locked_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.CharField(blank=True, max_length=500)),
            ],
            options={"db_table": "dating_moment_media_cleanup_jobs"},
        ),
        migrations.AddConstraint(
            model_name="datingmomentmediacleanupjob",
            constraint=models.UniqueConstraint(fields=("object_namespace", "object_key"), name="dating_moment_cleanup_object_unique"),
        ),
        migrations.AddIndex(
            model_name="datingmomentmediacleanupjob",
            index=models.Index(fields=["status", "available_at"], name="dating_moment_cleanup_queue_idx"),
        ),
    ]
