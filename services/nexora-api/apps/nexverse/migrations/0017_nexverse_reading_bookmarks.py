import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0001_initial"),
        ("nexverse", "0016_nexverse_published_document_source"),
    ]

    operations = [
        migrations.CreateModel(
            name="NexverseReadingBookmark",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("position_chars", models.PositiveIntegerField(default=0)),
                ("label", models.CharField(blank=True, max_length=100)),
                ("chapter", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reading_bookmarks", to="nexverse.nexversechapter")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="nexverse_reading_bookmarks", to="identity.nexorauser")),
                ("work", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reading_bookmarks", to="nexverse.nexversework")),
            ],
            options={"db_table": "nexverse_reading_bookmarks"},
        ),
        migrations.AddIndex(
            model_name="nexversereadingbookmark",
            index=models.Index(fields=["user", "work", "created_at"], name="nex_read_bm_user_work_idx"),
        ),
        migrations.AddConstraint(
            model_name="nexversereadingbookmark",
            constraint=models.CheckConstraint(condition=models.Q(("position_chars__gte", 0)), name="nex_read_bm_position_nonnegative"),
        ),
    ]
