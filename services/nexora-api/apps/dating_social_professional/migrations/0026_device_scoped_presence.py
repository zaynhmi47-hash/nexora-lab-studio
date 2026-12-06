import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0025_dating_message_idempotency"),
        ("identity", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="DatingDevicePresence",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("device_id", models.CharField(max_length=128)),
                ("active", models.BooleanField(default=True)),
                ("last_seen_at", models.DateTimeField(blank=True, null=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="device_presence", to="dating_social_professional.datingconversation")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dating_device_presence", to="identity.nexorauser")),
            ],
            options={"db_table": "dating_device_presence"},
        ),
        migrations.AddConstraint(
            model_name="datingdevicepresence",
            constraint=models.UniqueConstraint(fields=("user", "conversation", "device_id"), name="dating_device_presence_uniq"),
        ),
        migrations.AddIndex(
            model_name="datingdevicepresence",
            index=models.Index(fields=("conversation", "user", "active"), name="dating_device_conv_user_idx"),
        ),
        migrations.AddIndex(
            model_name="datingdevicepresence",
            index=models.Index(fields=("user", "active", "last_seen_at"), name="dating_device_user_active_idx"),
        ),
    ]
