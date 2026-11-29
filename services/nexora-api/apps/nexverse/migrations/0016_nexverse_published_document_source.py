from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0015_nexverse_upload_malware_scan"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="is_published_source",
            field=models.BooleanField(db_index=True, default=False),
        ),
    ]
