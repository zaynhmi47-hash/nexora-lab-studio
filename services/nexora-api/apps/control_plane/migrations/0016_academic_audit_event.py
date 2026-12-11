from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0015_incident_push_delivery"),
    ]

    operations = [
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
                    ("ACADEMIC_RESOURCE_CHANGED", "Academic resource changed"),
                ],
                db_index=True,
                max_length=64,
            ),
        ),
    ]
