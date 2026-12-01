from django.db import migrations, models


def deduplicate_document_page_bookmarks(apps, schema_editor):
    Bookmark = apps.get_model("nexverse", "NexverseDocumentPageBookmark")
    alias = schema_editor.connection.alias
    seen = set()
    duplicate_ids = []

    rows = (
        Bookmark._base_manager.using(alias)
        .order_by(
            "user_id",
            "document_id",
            "page_number",
            "-updated_at",
            "-created_at",
            "-id",
        )
        .values_list("id", "user_id", "document_id", "page_number")
        .iterator(chunk_size=1000)
    )
    for bookmark_id, user_id, document_id, page_number in rows:
        key = (user_id, document_id, page_number)
        if key in seen:
            duplicate_ids.append(bookmark_id)
        else:
            seen.add(key)

    manager = Bookmark._base_manager.using(alias)
    for start in range(0, len(duplicate_ids), 1000):
        manager.filter(pk__in=duplicate_ids[start:start + 1000]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0018_nexverse_document_page_reading"),
    ]

    operations = [
        migrations.RunPython(
            deduplicate_document_page_bookmarks,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="nexversedocumentpagebookmark",
            constraint=models.UniqueConstraint(
                fields=("user", "document", "page_number"),
                name="nex_doc_bm_user_doc_page_uniq",
            ),
        ),
    ]
