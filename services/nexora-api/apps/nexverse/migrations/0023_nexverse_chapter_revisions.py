import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0001_initial"),
        ("nexverse", "0022_nexverse_upload_completion_lease"),
    ]

    operations = [
        migrations.CreateModel(
            name="NexverseChapterRevision",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("version_updated_at", models.DateTimeField()),
                ("title", models.CharField(max_length=255)),
                ("summary", models.CharField(max_length=500, blank=True)),
                ("content", models.TextField()),
                ("is_free_preview", models.BooleanField(default=False)),
                ("chapter", models.ForeignKey(
                    to="nexverse.nexversechapter",
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="revisions",
                )),
                ("created_by", models.ForeignKey(
                    to="identity.nexorauser",
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="nexverse_chapter_revisions",
                )),
            ],
            options={
                "db_table": "nexverse_chapter_revisions",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="nexversechapterrevision",
            index=models.Index(fields=["chapter", "-created_at"], name="nex_ch_rev_ch_created_idx"),
        ),
    ]
