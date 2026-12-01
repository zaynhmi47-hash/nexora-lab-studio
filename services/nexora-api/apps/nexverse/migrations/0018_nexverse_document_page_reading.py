import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0001_initial"),
        ("nexverse", "0017_nexverse_reading_bookmarks"),
    ]

    operations = [
        migrations.CreateModel(
            name="NexverseDocumentReadingProgress",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("current_page", models.PositiveSmallIntegerField(default=1)),
                ("total_pages", models.PositiveSmallIntegerField()),
                ("progress_percent", models.PositiveSmallIntegerField(default=0)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="document_reading_progress", to="nexverse.nexverseuploadsession")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="nexverse_document_progress", to="identity.nexorauser")),
                ("work", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="document_reading_progress", to="nexverse.nexversework")),
            ],
            options={"db_table": "nexverse_document_reading_progress"},
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentreadingprogress",
            constraint=models.UniqueConstraint(fields=("user", "document"), name="nex_doc_progress_user_doc_uniq"),
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentreadingprogress",
            constraint=models.CheckConstraint(condition=models.Q(("current_page__gte", 1)), name="nex_doc_progress_page_positive"),
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentreadingprogress",
            constraint=models.CheckConstraint(condition=models.Q(("total_pages__gte", 1)), name="nex_doc_progress_total_positive"),
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentreadingprogress",
            constraint=models.CheckConstraint(condition=models.Q(("current_page__lte", models.F("total_pages"))), name="nex_doc_progress_page_lte_total"),
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentreadingprogress",
            constraint=models.CheckConstraint(condition=models.Q(("progress_percent__gte", 0), ("progress_percent__lte", 100)), name="nex_doc_progress_percent_range"),
        ),
        migrations.AddIndex(
            model_name="nexversedocumentreadingprogress",
            index=models.Index(fields=["user", "updated_at"], name="nex_doc_progress_user_idx"),
        ),
        migrations.CreateModel(
            name="NexverseDocumentPageBookmark",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("page_number", models.PositiveSmallIntegerField()),
                ("label", models.CharField(blank=True, max_length=100)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="page_bookmarks", to="nexverse.nexverseuploadsession")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="nexverse_document_page_bookmarks", to="identity.nexorauser")),
                ("work", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="document_page_bookmarks", to="nexverse.nexversework")),
            ],
            options={"db_table": "nexverse_document_page_bookmarks"},
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentpagebookmark",
            constraint=models.CheckConstraint(condition=models.Q(("page_number__gte", 1)), name="nex_doc_bm_page_positive"),
        ),
        migrations.AddIndex(
            model_name="nexversedocumentpagebookmark",
            index=models.Index(fields=["user", "document", "page_number"], name="nex_doc_bm_user_doc_page_idx"),
        ),
    ]
