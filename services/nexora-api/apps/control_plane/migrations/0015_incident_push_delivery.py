import uuid

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0014_incident_escalation_notifications"),
        ("identity", "0004_device_push_token"),
    ]

    operations = [
        migrations.CreateModel(
            name="ControlPlaneIncidentPushDelivery",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("sending", "Sending"), ("retry", "Retry scheduled"), ("sent", "Sent"), ("failed", "Failed"), ("skipped", "Skipped")], db_index=True, default="pending", max_length=16)),
                ("attempt_count", models.PositiveSmallIntegerField(default=0)),
                ("next_attempt_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("last_attempt_at", models.DateTimeField(blank=True, null=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("provider_message_id", models.CharField(blank=True, default="", max_length=180)),
                ("last_error_code", models.CharField(blank=True, default="", max_length=64)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("device", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="control_plane_push_deliveries", to="identity.identitydevice")),
                ("notification", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="push_deliveries", to="control_plane.controlplaneincidentnotification")),
            ],
            options={"db_table": "control_plane_incident_push_deliveries"},
        ),
        migrations.AddConstraint(
            model_name="controlplaneincidentpushdelivery",
            constraint=models.UniqueConstraint(fields=("notification", "device"), name="cp_inc_push_notif_device_uniq"),
        ),
        migrations.AddIndex(
            model_name="controlplaneincidentpushdelivery",
            index=models.Index(fields=["status", "next_attempt_at"], name="cp_inc_push_status_due_idx"),
        ),
        migrations.AddIndex(
            model_name="controlplaneincidentpushdelivery",
            index=models.Index(fields=["device", "status"], name="cp_inc_push_device_status_idx"),
        ),
    ]
