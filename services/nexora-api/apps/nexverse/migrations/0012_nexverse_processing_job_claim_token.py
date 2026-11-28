from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("nexverse", "0011_nexverse_asset_processing_jobs"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexverseassetprocessingjob",
            name="claim_token",
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
    ]
