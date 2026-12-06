import uuid

from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q
import django.utils.timezone


def copy_legacy_dating_birth_dates(apps, schema_editor):
    NexoraUser = apps.get_model("identity", "NexoraUser")
    DatingProfile = apps.get_model("dating_social_professional", "DatingProfile")
    database = schema_editor.connection.alias
    for profile in DatingProfile.objects.using(database).exclude(birth_date__isnull=True).iterator():
        NexoraUser.objects.using(database).filter(
            pk=profile.user_id, birth_date__isnull=True
        ).update(
            birth_date=profile.birth_date,
            birth_date_source="legacy_import",
            birth_date_recorded_at=django.utils.timezone.now(),
        )


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0003_login_verified_event"),
        ("dating_social_professional", "0028_device_scoped_presence"),
    ]

    operations = [
        migrations.AddField(
            model_name="nexorauser",
            name="birth_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="nexorauser",
            name="birth_date_source",
            field=models.CharField(blank=True, choices=[("self_declared", "Self declared"), ("legacy_import", "Legacy import"), ("verified_correction", "Verified correction")], max_length=32),
        ),
        migrations.AddField(
            model_name="nexorauser",
            name="birth_date_recorded_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="nexorauser",
            name="birth_date_verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(copy_legacy_dating_birth_dates, migrations.RunPython.noop),
        migrations.CreateModel(
            name="IdentityBirthDateCorrectionRequest",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("previous_birth_date", models.DateField(blank=True, null=True)),
                ("requested_birth_date", models.DateField()),
                ("reason", models.TextField(max_length=1000)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"), ("cancelled", "Cancelled")], db_index=True, default="pending", max_length=16)),
                ("review_note", models.CharField(blank=True, max_length=1000)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("reviewer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reviewed_birth_date_requests", to="identity.nexorauser")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="birth_date_correction_requests", to="identity.nexorauser")),
            ],
            options={"db_table": "identity_birth_date_correction_requests", "ordering": ("-created_at",)},
        ),
        migrations.AddConstraint(
            model_name="identitybirthdatecorrectionrequest",
            constraint=models.UniqueConstraint(fields=("user",), condition=Q(status="pending", deleted_at__isnull=True), name="identity_one_pending_birthdate_request"),
        ),
        migrations.AddIndex(
            model_name="identitybirthdatecorrectionrequest",
            index=models.Index(fields=("status", "created_at"), name="identity_birth_req_status_idx"),
        ),
    ]
