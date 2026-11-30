import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("health", "0009_attachment_audit_actions")]

    operations = [
        migrations.AlterField(
            model_name="healthaccessauditevent",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="health_access_audit_actions",
                to="identity.nexorauser",
            ),
        ),
        migrations.AddField(
            model_name="healthaccessauditevent",
            name="actor_kind",
            field=models.CharField(
                choices=[("user", "User"), ("system", "System")],
                default="user",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="healthaccessauditevent",
            name="actor_label",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="medicalrecordattachment",
            name="scan_status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending scan"),
                    ("scanning", "Scanning"),
                    ("clean", "Clean"),
                    ("quarantined", "Quarantined"),
                ],
                db_index=True,
                default="pending",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="scan_started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="scan_attempts",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="medicalrecordattachment",
            name="scan_last_error",
            field=models.CharField(blank=True, max_length=240),
        ),
    ]
