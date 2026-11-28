from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0013_nexverse_manuscript_extraction_jobs"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexversemanuscriptextractionjob",
            name="result_sha256",
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name="nexversemanuscriptextractionjob",
            name="result_expires_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
