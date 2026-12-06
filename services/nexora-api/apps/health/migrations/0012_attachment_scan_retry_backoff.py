from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("health", "0011_attachment_scan_claim_token")]

    operations = [
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="scan_next_attempt_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
