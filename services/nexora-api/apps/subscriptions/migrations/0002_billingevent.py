import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("subscriptions", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="BillingEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("provider", models.CharField(max_length=32)),
                ("event_id", models.CharField(max_length=255)),
                ("event_type", models.CharField(max_length=120)),
                ("payload_sha256", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("verified", "Verified"), ("processed", "Processed"), ("rejected", "Rejected")], db_index=True, default="verified", max_length=16)),
                ("verified_at", models.DateTimeField()),
                ("processed_at", models.DateTimeField(blank=True, null=True)),
                ("error_code", models.CharField(blank=True, max_length=64)),
            ],
            options={
                "db_table": "billing_events",
                "indexes": [models.Index(fields=["status", "created_at"], name="billing_event_status_created_idx")],
                "constraints": [models.UniqueConstraint(fields=("provider", "event_id"), name="billing_provider_event_unique")],
            },
        ),
    ]
