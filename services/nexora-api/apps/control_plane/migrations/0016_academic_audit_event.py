from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0015_incident_push_delivery"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="controlplaneauditevent",
            old_name="control_pla_event_t_6d2f5a_idx",
            new_name="control_pla_event_t_e4e705_idx",
        ),
        migrations.RenameIndex(
            model_name="controlplaneauditevent",
            old_name="control_pla_actor_i_3e7c42_idx",
            new_name="control_pla_actor_i_cea845_idx",
        ),
        migrations.RenameIndex(
            model_name="controlplaneauditevent",
            old_name="control_pla_target_i_5e2a11_idx",
            new_name="control_pla_target__519eb8_idx",
        ),
        migrations.RenameIndex(
            model_name="controlplaneworkerheartbeat",
            old_name="control_pla_applica_8bcf7a_idx",
            new_name="control_pla_applica_1c1f24_idx",
        ),
        migrations.RenameIndex(
            model_name="controlplaneworkerheartbeat",
            old_name="control_pla_last_st_1e9c63_idx",
            new_name="control_pla_last_st_df4051_idx",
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
                    ("ACADEMIC_RESOURCE_CHANGED", "Academic resource changed"),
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
