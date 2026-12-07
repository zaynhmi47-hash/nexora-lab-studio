from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0018_nexverse_document_page_reading"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="resumable_session_uri_encrypted",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="resumable_offset_bytes",
            field=models.PositiveBigIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="resumable_session_created_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="resumable_chunk_size_bytes",
            field=models.PositiveIntegerField(default=5242880),
        ),
    ]
