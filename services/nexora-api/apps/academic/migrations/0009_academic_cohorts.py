import django.core.validators
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0008_curriculum_version_management"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicCohort",
            fields=[
                ("id", models.UUIDField(primary_key=True, serialize=False, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True, db_index=True)),
                ("code", models.CharField(max_length=40)),
                ("name", models.CharField(blank=True, max_length=120)),
                ("admission_year", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(2000), django.core.validators.MaxValueValidator(2200)])),
                ("is_active", models.BooleanField(db_index=True, default=True)),
                ("curriculum_version", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cohorts", to="academic.academiccurriculumversion")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_cohorts", to="organizations.organization")),
                ("program", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cohorts", to="academic.academicprogram")),
            ],
            options={
                "db_table": "academic_cohorts",
                "ordering": ("-admission_year", "program__code", "code"),
            },
        ),
        migrations.AddConstraint(
            model_name="academiccohort",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "program", "admission_year"), name="academic_cohort_program_year_unique"),
        ),
        migrations.AddConstraint(
            model_name="academiccohort",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "code"), name="academic_cohort_org_code_unique"),
        ),
        migrations.AddIndex(
            model_name="academiccohort",
            index=models.Index(fields=["organization", "program", "admission_year"], name="acad_cohort_lookup_idx"),
        ),
        migrations.AddField(
            model_name="academicclassroom",
            name="cohort",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="classrooms", to="academic.academiccohort"),
        ),
    ]
