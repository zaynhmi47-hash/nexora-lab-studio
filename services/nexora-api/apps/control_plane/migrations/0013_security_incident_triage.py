import uuid

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0012_operator_action_actor_created_index"),
        ("identity", "0003_login_verified_event"),
    ]

    operations = [
        migrations.CreateModel(
            name="ControlPlaneSecurityIncident",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("alert_id", models.CharField(max_length=80)),
                ("source_key", models.CharField(max_length=120, unique=True)),
                ("source", models.CharField(max_length=64)),
                ("severity", models.CharField(choices=[("critical", "Critical"), ("warning", "Warning"), ("info", "Informational")], max_length=16)),
                ("title", models.CharField(max_length=180)),
                ("summary", models.CharField(max_length=500)),
                ("status", models.CharField(choices=[("open", "Open"), ("acknowledged", "Acknowledged"), ("investigating", "Investigating"), ("resolved", "Resolved"), ("false_positive", "False positive")], db_index=True, default="open", max_length=24)),
                ("notes", models.TextField(blank=True, default="")),
                ("resolution_code", models.CharField(blank=True, default="", max_length=32)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("acknowledged_at", models.DateTimeField(blank=True, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_control_plane_incidents", to="identity.nexorauser")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_control_plane_incidents", to="identity.nexorauser")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="updated_control_plane_incidents", to="identity.nexorauser")),
            ],
            options={"db_table": "control_plane_security_incidents", "ordering": ("-updated_at", "-id")},
        ),
        migrations.AddIndex(
            model_name="controlplanesecurityincident",
            index=models.Index(fields=["status", "-updated_at"], name="cp_incident_status_updated_idx"),
        ),
        migrations.AddIndex(
            model_name="controlplanesecurityincident",
            index=models.Index(fields=["assigned_to", "status"], name="cp_incident_assignee_status_idx"),
        ),
        migrations.AlterField(
            model_name="controlplaneauditevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("CONTROL_PLANE_LOGIN", "Control Center login"),
                    ("CONTROL_PLANE_LOGIN_FAILED", "Control Center login failed"),
                    ("PRINCIPAL_ROLE_CHANGED", "Principal role changed"),
                    ("PRINCIPAL_ENABLED", "Principal enabled"),
                    ("PRINCIPAL_DISABLED", "Principal disabled"),
                    ("BOOTSTRAP_COMPLETED", "Bootstrap completed"),
                    ("BOOTSTRAP_REJECTED", "Bootstrap rejected"),
                    ("TELEMETRY_CLEARED", "Request telemetry cleared"),
                    ("NEXVERSE_UPLOAD_TRANSFER_FAILED", "Nexverse upload transfer failed"),
                    ("NEXVERSE_UPLOAD_TRANSFER_RECONCILED", "Nexverse upload transfer reconciled"),
                    ("NEXVERSE_UPLOAD_RECOVERY_CONFLICT", "Nexverse upload recovery idempotency conflict"),
                    ("SECURITY_INCIDENT_CREATED", "Security incident created"),
                    ("SECURITY_INCIDENT_UPDATED", "Security incident triage updated"),
                ],
                db_index=True,
                max_length=64,
            ),
        ),
    ]
