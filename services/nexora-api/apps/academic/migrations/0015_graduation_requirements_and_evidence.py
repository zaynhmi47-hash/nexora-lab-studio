import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0014_academic_issued_document_types"),
        ("identity", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicGraduationRequirement",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("key", models.SlugField(max_length=48)),
                ("requirement_type", models.CharField(choices=[
                    ("thesis", "Thesis / final project"), ("study_duration", "Study duration"),
                    ("finance", "Financial clearance"), ("library", "Library clearance"),
                    ("administrative", "Administrative clearance"), ("laboratory", "Laboratory clearance"),
                    ("other", "Other institutional requirement"),
                ], max_length=24)),
                ("label", models.CharField(max_length=120)),
                ("description", models.TextField(blank=True)),
                ("is_mandatory", models.BooleanField(default=True)),
                ("is_active", models.BooleanField(db_index=True, default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("cohort", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="graduation_requirements", to="academic.academiccohort")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_graduation_requirements", to="organizations.organization")),
            ],
            options={"db_table": "academic_graduation_requirements", "ordering": ("sort_order", "label")},
        ),
        migrations.AddConstraint(
            model_name="academicgraduationrequirement",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "cohort", "key"), name="acad_grad_req_cohort_key_unique"),
        ),
        migrations.AddIndex(
            model_name="academicgraduationrequirement",
            index=models.Index(fields=["organization", "cohort", "is_active"], name="acad_grad_req_cohort_idx"),
        ),
        migrations.CreateModel(
            name="AcademicGraduationRequirementEvidence",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("version", models.PositiveSmallIntegerField()),
                ("status", models.CharField(choices=[("pending", "Pending review"), ("verified", "Verified"), ("rejected", "Rejected")], default="pending", max_length=12)),
                ("evidence_reference", models.CharField(max_length=500)),
                ("submission_note", models.TextField(blank=True)),
                ("reviewer_note", models.TextField(blank=True)),
                ("submitted_at", models.DateTimeField()),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("membership", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_requirement_evidence", to="organizations.membership")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_requirement_evidence", to="organizations.organization")),
                ("requirement", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evidence_records", to="academic.academicgraduationrequirement")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_evidence_reviews", to="identity.nexorauser")),
                ("submitted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_graduation_evidence_submissions", to="identity.nexorauser")),
            ],
            options={"db_table": "academic_graduation_requirement_evidence", "ordering": ("-version",)},
        ),
        migrations.AddConstraint(
            model_name="academicgraduationrequirementevidence",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "requirement", "membership", "version"), name="acad_grad_evidence_version_unique"),
        ),
        migrations.AddIndex(
            model_name="academicgraduationrequirementevidence",
            index=models.Index(fields=["organization", "membership", "requirement", "-version"], name="acad_grad_evidence_latest_idx"),
        ),
    ]
