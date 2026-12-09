import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0001_initial"),
        ("control_plane", "0009_nexverse_upload_transfer_audit_events"),
    ]

    operations = [
        migrations.CreateModel(
            name="ControlPlaneOperatorAction",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("idempotency_key_hash", models.CharField(max_length=64)),
                ("request_fingerprint", models.CharField(max_length=64)),
                ("action_type", models.CharField(max_length=64)),
                ("target_session_id", models.UUIDField()),
                ("status", models.CharField(choices=[("processing", "Processing"), ("completed", "Completed")], default="processing", max_length=16)),
                ("response_status", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("response_payload", models.JSONField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="control_plane_operator_actions", to="identity.nexorauser")),
            ],
            options={
                "db_table": "control_plane_operator_actions",
                "indexes": [
                    models.Index(fields=["action_type", "-created_at"], name="cp_operator_action_type_idx"),
                    models.Index(fields=["target_session_id", "-created_at"], name="cp_operator_target_idx"),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="controlplaneoperatoraction",
            constraint=models.UniqueConstraint(fields=("actor", "idempotency_key_hash"), name="control_plane_operator_idem_unique"),
        ),
    ]
