from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("control_plane", "0007_audit_identity_protection")]

    operations = [
        migrations.CreateModel(
            name="ControlPlaneWorkerHeartbeat",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("component_id", models.SlugField(max_length=100)),
                ("instance_id", models.CharField(default="default", max_length=100)),
                ("application", models.CharField(max_length=40)),
                ("name", models.CharField(max_length=120)),
                ("component_type", models.CharField(choices=[("worker", "Worker"), ("scheduler", "Scheduler")], max_length=16)),
                ("status", models.CharField(choices=[("running", "Running"), ("succeeded", "Succeeded"), ("failed", "Failed")], max_length=16)),
                ("last_started_at", models.DateTimeField()),
                ("last_finished_at", models.DateTimeField(blank=True, null=True)),
                ("last_success_at", models.DateTimeField(blank=True, null=True)),
                ("last_error_type", models.CharField(blank=True, max_length=64)),
                ("run_count", models.PositiveBigIntegerField(default=0)),
            ],
            options={"db_table": "control_plane_worker_heartbeats"},
        ),
        migrations.AddConstraint(
            model_name="controlplaneworkerheartbeat",
            constraint=models.UniqueConstraint(fields=("component_id", "instance_id"), name="control_plane_worker_instance_unique"),
        ),
        migrations.AddIndex(
            model_name="controlplaneworkerheartbeat",
            index=models.Index(fields=["application", "component_type", "status"], name="control_pla_applica_8bcf7a_idx"),
        ),
        migrations.AddIndex(
            model_name="controlplaneworkerheartbeat",
            index=models.Index(fields=["last_started_at"], name="control_pla_last_st_1e9c63_idx"),
        ),
    ]
