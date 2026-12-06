from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("control_plane", "0007_audit_identity_protection")]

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
                    ("BIRTH_DATE_CORRECTION_SUBMITTED", "Birth date correction submitted"),
                    ("BIRTH_DATE_CORRECTION_APPROVED", "Birth date correction approved"),
                    ("BIRTH_DATE_CORRECTION_REJECTED", "Birth date correction rejected"),
                ],
                db_index=True,
                max_length=64,
            ),
        ),
    ]
