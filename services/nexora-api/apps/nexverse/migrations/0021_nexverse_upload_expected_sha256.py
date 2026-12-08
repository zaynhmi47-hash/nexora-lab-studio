from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0020_nexverse_resumable_upload_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexverseuploadsession",
            name="expected_sha256",
            field=models.CharField(blank=True, max_length=64),
        ),
    ]
