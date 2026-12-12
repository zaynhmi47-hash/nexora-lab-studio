import uuid

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0009_academic_cohorts"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicGraduationPolicy",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("minimum_total_credit_units", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("minimum_elective_credit_units", models.PositiveSmallIntegerField(default=0)),
                ("require_all_required_courses", models.BooleanField(default=True)),
                ("is_active", models.BooleanField(db_index=True, default=True)),
                ("cohort", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="graduation_policy", to="academic.academiccohort")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_graduation_policies", to="organizations.organization")),
            ],
            options={"db_table": "academic_graduation_policies"},
        ),
        migrations.AddIndex(
            model_name="academicgraduationpolicy",
            index=models.Index(fields=["organization", "is_active"], name="acad_grad_policy_org_idx"),
        ),
    ]
