import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("career", "0001_initial"),
        ("identity", "0001_initial"),
        ("organizations", "0002_add_membership_role"),
    ]

    operations = [
        migrations.CreateModel(
            name="CareerProjectShareGrant",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("granted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="career_project_grants_created", to="identity.nexorauser")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="career_project_share_grants", to="organizations.organization")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="career_project_share_grants", to="identity.nexorauser")),
                ("project", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="share_grants", to="career.careerproject")),
                ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="career_project_grants_revoked", to="identity.nexorauser")),
            ],
            options={"db_table": "career_project_share_grants"},
        ),
        migrations.AddConstraint(
            model_name="careerprojectsharegrant",
            constraint=models.UniqueConstraint(
                fields=("project", "organization"),
                condition=models.Q(("deleted_at__isnull", True), ("revoked_at__isnull", True)),
                name="career_share_active_project_org_uq",
            ),
        ),
        migrations.AddIndex(
            model_name="careerprojectsharegrant",
            index=models.Index(fields=["owner", "created_at"], name="career_share_owner_created_idx"),
        ),
        migrations.AddIndex(
            model_name="careerprojectsharegrant",
            index=models.Index(fields=["organization", "revoked_at"], name="career_share_org_revoked_idx"),
        ),
        migrations.CreateModel(
            name="CareerProjectShareEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("action", models.CharField(choices=[("shared", "Shared"), ("revoked", "Revoked")], max_length=12)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="career_project_share_actions", to="identity.nexorauser")),
                ("grant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="career.careerprojectsharegrant")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="career_project_share_events", to="organizations.organization")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="career_project_share_events", to="identity.nexorauser")),
                ("project", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="share_events", to="career.careerproject")),
            ],
            options={"db_table": "career_project_share_events", "ordering": ("occurred_at", "created_at")},
        ),
        migrations.AddIndex(
            model_name="careerprojectshareevent",
            index=models.Index(fields=["owner", "occurred_at"], name="career_share_event_owner_idx"),
        ),
    ]
