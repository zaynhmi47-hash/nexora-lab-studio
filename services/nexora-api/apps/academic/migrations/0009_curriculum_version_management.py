import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0008_course_competency_mapping"),
        ("identity", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicCurriculumVersion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("code", models.CharField(max_length=32)),
                ("title", models.CharField(max_length=120)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("published", "Published"), ("retired", "Retired")], db_index=True, default="draft", max_length=12)),
                ("effective_from", models.DateField(blank=True, null=True)),
                ("effective_until", models.DateField(blank=True, null=True)),
                ("notes", models.TextField(blank=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("retired_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_academic_curriculum_versions", to="identity.nexorauser")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_curriculum_versions", to="organizations.organization")),
                ("program", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="curriculum_versions", to="academic.academicprogram")),
                ("published_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="published_academic_curriculum_versions", to="identity.nexorauser")),
            ],
            options={"db_table": "academic_curriculum_versions", "ordering": ("program__code", "-created_at", "code")},
        ),
        migrations.AddConstraint(
            model_name="academiccurriculumversion",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("program", "code"), name="acad_curriculum_version_code_unique"),
        ),
        migrations.AddConstraint(
            model_name="academiccurriculumversion",
            constraint=models.CheckConstraint(condition=models.Q(("effective_until__isnull", True), ("effective_from__isnull", True), ("effective_until__gte", models.F("effective_from")), _connector="OR"), name="acad_curriculum_version_dates_valid"),
        ),
        migrations.AddIndex(
            model_name="academiccurriculumversion",
            index=models.Index(fields=["organization", "program", "status"], name="acad_curr_version_idx"),
        ),
    ]
