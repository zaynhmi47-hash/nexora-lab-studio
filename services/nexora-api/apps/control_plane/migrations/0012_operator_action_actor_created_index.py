from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("control_plane", "0011_upload_recovery_idempotency_audit"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="controlplaneoperatoraction",
            index=models.Index(
                fields=["actor", "-created_at"],
                name="cp_operator_actor_created_idx",
            ),
        ),
    ]
