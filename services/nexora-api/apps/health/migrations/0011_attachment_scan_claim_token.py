import django.db.models
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("health", "0010_attachment_scan_queue")]

    operations = [
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="scan_claim_token",
            field=django.db.models.UUIDField(blank=True, editable=False, null=True),
        ),
    ]
