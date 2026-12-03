import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0022_date_plan_reminder_engine"),
    ]

    operations = [
        migrations.CreateModel(
            name="DatingPushDeliveryOutbox",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("processing", "Processing"), ("sent", "Sent"), ("failed", "Failed"), ("cancelled", "Cancelled")], db_index=True, default="pending", max_length=16)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("available_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("locked_at", models.DateTimeField(blank=True, null=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("notification", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="push_deliveries", to="dating_social_professional.datingnotification")),
                ("push_token", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="deliveries", to="dating_social_professional.datingpushtoken")),
            ],
            options={"db_table": "dating_push_delivery_outbox"},
        ),
        migrations.AddConstraint(
            model_name="datingpushdeliveryoutbox",
            constraint=models.UniqueConstraint(fields=("notification", "push_token"), name="dating_push_delivery_notification_token_unique"),
        ),
        migrations.AddIndex(
            model_name="datingpushdeliveryoutbox",
            index=models.Index(fields=["status", "available_at"], name="dating_push_delivery_queue_idx"),
        ),
    ]
