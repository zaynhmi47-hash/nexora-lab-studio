import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0015_medication_weekdays"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MedicalRecordRevision",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("revision_number", models.PositiveIntegerField()),
                ("snapshot", models.JSONField()),
                ("change_reason", models.CharField(blank=True, max_length=500)),
                ("changed_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="health_record_revisions", to=settings.AUTH_USER_MODEL)),
                ("record", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="revisions", to="health.medicalrecord")),
            ],
            options={
                "db_table": "health_medical_record_revisions",
                "ordering": ("-revision_number",),
            },
        ),
        migrations.AddConstraint(
            model_name="medicalrecordrevision",
            constraint=models.UniqueConstraint(fields=("record", "revision_number"), name="health_record_revision_unique"),
        ),
        migrations.AddIndex(
            model_name="medicalrecordrevision",
            index=models.Index(fields=["record", "created_at"], name="health_record_revision_time_idx"),
        ),
    ]
