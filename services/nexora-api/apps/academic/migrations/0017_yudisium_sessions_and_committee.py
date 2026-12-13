import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0016_graduation_evidence_storage_metadata"),
        ("identity", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicYudisiumSession",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("title", models.CharField(max_length=160)),
                ("scheduled_at", models.DateTimeField()),
                ("location", models.CharField(blank=True, max_length=180)),
                ("meeting_url", models.URLField(blank=True, max_length=500)),
                ("quorum_required", models.PositiveSmallIntegerField(default=3)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("scheduled", "Scheduled"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="draft", max_length=16)),
                ("minutes", models.TextField(blank=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("cohort", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="yudisium_sessions", to="academic.academiccohort")),
                ("completed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="completed_academic_yudisium_sessions", to="identity.nexorauser")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_academic_yudisium_sessions", to="identity.nexorauser")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_yudisium_sessions", to="organizations.organization")),
            ],
            options={"db_table": "academic_yudisium_sessions", "ordering": ("-scheduled_at",)},
        ),
        migrations.AddIndex(
            model_name="academicyudisiumsession",
            index=models.Index(fields=["organization", "cohort", "status"], name="acad_yudisium_cohort_idx"),
        ),
        migrations.CreateModel(
            name="AcademicYudisiumCommitteeMember",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("role", models.CharField(choices=[("chair", "Chair"), ("secretary", "Secretary"), ("member", "Committee member")], default="member", max_length=16)),
                ("attendance", models.CharField(choices=[("pending", "Pending"), ("present", "Present"), ("absent", "Absent")], default="pending", max_length=12)),
                ("attendance_note", models.CharField(blank=True, max_length=240)),
                ("attendance_updated_at", models.DateTimeField(blank=True, null=True)),
                ("added_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_yudisium_committee_additions", to="identity.nexorauser")),
                ("attendance_updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="academic_yudisium_attendance_updates", to="identity.nexorauser")),
                ("membership", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_yudisium_committee_assignments", to="organizations.membership")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_yudisium_committee_members", to="organizations.organization")),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="committee_members", to="academic.academicyudisiumsession")),
            ],
            options={"db_table": "academic_yudisium_committee_members", "ordering": ("role", "membership_id")},
        ),
        migrations.AddConstraint(
            model_name="academicyudisiumcommitteemember",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("session", "membership"), name="acad_yudisium_member_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicyudisiumcommitteemember",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("role", "chair")), fields=("session",), name="acad_yudisium_chair_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicyudisiumcommitteemember",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("role", "secretary")), fields=("session",), name="acad_yudisium_secretary_unique"),
        ),
        migrations.AddIndex(
            model_name="academicyudisiumcommitteemember",
            index=models.Index(fields=["organization", "session", "attendance"], name="acad_yudisium_attend_idx"),
        ),
    ]
