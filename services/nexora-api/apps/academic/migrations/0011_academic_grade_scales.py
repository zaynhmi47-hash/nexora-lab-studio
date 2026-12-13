import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0010_graduation_policy"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicGradeScale",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("title", models.CharField(max_length=120)),
                ("version", models.PositiveSmallIntegerField(default=1)),
                ("minimum_score", models.DecimalField(decimal_places=2, default=0, max_digits=7)),
                ("maximum_score", models.DecimalField(decimal_places=2, default=100, max_digits=7)),
                ("repeat_attempt_policy", models.CharField(choices=[("latest", "Latest attempt"), ("highest", "Highest score"), ("all", "Count every attempt")], max_length=12)),
                ("is_active", models.BooleanField(db_index=True, default=True)),
                ("program", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="grade_scales", to="academic.academicprogram")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_grade_scales", to="organizations.organization")),
            ],
            options={"db_table": "academic_grade_scales"},
        ),
        migrations.AddConstraint(
            model_name="academicgradescale",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "program", "version"), name="acad_grade_scale_version_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicgradescale",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("is_active", True)), fields=("organization", "program"), name="acad_grade_scale_active_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicgradescale",
            constraint=models.CheckConstraint(condition=models.Q(("maximum_score__gt", models.F("minimum_score"))), name="acad_grade_scale_score_range"),
        ),
        migrations.AddIndex(
            model_name="academicgradescale",
            index=models.Index(fields=["organization", "program", "is_active"], name="acad_grade_scale_active_idx"),
        ),
        migrations.CreateModel(
            name="AcademicGradeScaleBand",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("minimum_score", models.DecimalField(decimal_places=2, max_digits=7)),
                ("maximum_score", models.DecimalField(decimal_places=2, max_digits=7)),
                ("grade_letter", models.CharField(max_length=5)),
                ("grade_point", models.DecimalField(decimal_places=2, max_digits=4)),
                ("is_passing", models.BooleanField(default=True)),
                ("position", models.PositiveSmallIntegerField(default=0)),
                ("scale", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="bands", to="academic.academicgradescale")),
            ],
            options={"db_table": "academic_grade_scale_bands", "ordering": ("position", "minimum_score")},
        ),
        migrations.AddConstraint(
            model_name="academicgradescaleband",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("scale", "grade_letter"), name="acad_grade_scale_letter_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicgradescaleband",
            constraint=models.CheckConstraint(condition=models.Q(("maximum_score__gte", models.F("minimum_score"))), name="acad_grade_scale_band_range"),
        ),
        migrations.AddConstraint(
            model_name="academicgradescaleband",
            constraint=models.CheckConstraint(condition=models.Q(("grade_point__gte", 0)), name="acad_grade_scale_point_nonnegative"),
        ),
    ]
