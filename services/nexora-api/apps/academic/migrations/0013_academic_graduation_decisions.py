import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0012_academic_issued_documents"),
        ("identity", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicGraduationDecision",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("version", models.PositiveSmallIntegerField()),
                ("decision", models.CharField(choices=[("approved", "Approved"), ("rejected", "Rejected")], max_length=12)),
                ("reference_number", models.CharField(max_length=80)),
                ("reason", models.TextField()),
                ("readiness_snapshot", models.JSONField()),
                ("decided_at", models.DateTimeField()),
                ("cohort", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="graduation_decisions", to="academic.academiccohort")),
                ("decided_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_decisions", to="identity.nexorauser")),
                ("membership", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_decisions", to="organizations.membership")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_decisions", to="organizations.organization")),
            ],
            options={"db_table": "academic_graduation_decisions", "ordering": ("-version",)},
        ),
        migrations.AddConstraint(
            model_name="academicgraduationdecision",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("organization", "membership", "cohort", "version"),
                name="acad_grad_decision_version_unique",
            ),
        ),
        migrations.AddIndex(
            model_name="academicgraduationdecision",
            index=models.Index(fields=["organization", "membership", "cohort", "-version"], name="acad_grad_dec_member_idx"),
        ),
    ]
