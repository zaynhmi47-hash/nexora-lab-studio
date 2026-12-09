import uuid

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0013_security_incident_triage"),
        ("identity", "0003_login_verified_event"),
    ]

    operations = [
        migrations.AddField(
            model_name="controlplanesecurityincident",
            name="acknowledgement_due_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="controlplanesecurityincident",
            name="resolution_due_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="controlplanesecurityincident",
            name="escalation_level",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="controlplanesecurityincident",
            name="escalated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="ControlPlaneIncidentNotification",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("level", models.PositiveSmallIntegerField(choices=[(1, "Acknowledgement overdue"), (2, "Resolution overdue")])),
                ("title", models.CharField(max_length=160)),
                ("body", models.CharField(max_length=320)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("incident", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="control_plane.controlplanesecurityincident")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="control_plane_incident_notifications", to="identity.nexorauser")),
            ],
            options={"db_table": "control_plane_incident_notifications"},
        ),
        migrations.AddConstraint(
            model_name="controlplaneincidentnotification",
            constraint=models.UniqueConstraint(fields=("incident", "recipient", "level"), name="cp_inc_notif_inc_rec_level_uniq"),
        ),
        migrations.AddIndex(
            model_name="controlplaneincidentnotification",
            index=models.Index(fields=["recipient", "read_at", "-created_at"], name="cp_inc_notif_rec_read_idx"),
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
                    ("SECURITY_INCIDENT_ESCALATED", "Security incident escalated"),
                    ("SECURITY_INCIDENT_NOTIFICATION_READ", "Security incident notification read"),
                ],
                db_index=True,
                max_length=64,
            ),
        ),
    ]
