import django.db.models.deletion
import apps.academic.models.issued_document
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0011_academic_grade_scales"),
        ("identity", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicIssuedDocument",
            fields=[
                ("id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("document_type", models.CharField(choices=[("transcript", "Official transcript")], max_length=24)),
                ("serial_number", models.CharField(max_length=64)),
                ("public_token", models.CharField(default=apps.academic.models.issued_document.generate_public_token, max_length=64, unique=True)),
                ("document_snapshot", models.JSONField()),
                ("content_hash", models.CharField(max_length=64)),
                ("status", models.CharField(choices=[("issued", "Issued"), ("revoked", "Revoked")], db_index=True, default="issued", max_length=12)),
                ("issued_at", models.DateTimeField()),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revocation_reason", models.TextField(blank=True)),
                ("issued_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issued_academic_documents", to="identity.nexorauser")),
                ("membership", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_issued_documents", to="organizations.membership")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_issued_documents", to="organizations.organization")),
                ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="revoked_academic_documents", to="identity.nexorauser")),
            ],
            options={"db_table": "academic_issued_documents", "ordering": ("-issued_at",)},
        ),
        migrations.AddConstraint(
            model_name="academicissueddocument",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("organization", "serial_number"), name="acad_issued_doc_serial_unique"),
        ),
        migrations.AddConstraint(
            model_name="academicissueddocument",
            constraint=models.CheckConstraint(
                condition=models.Q(models.Q(("status", "issued"), ("revoked_at__isnull", True), ("revoked_by__isnull", True)), models.Q(("status", "revoked"), ("revoked_at__isnull", False), ("revoked_by__isnull", False)), _connector="OR"),
                name="acad_issued_doc_revocation_state",
            ),
        ),
        migrations.AddIndex(
            model_name="academicissueddocument",
            index=models.Index(fields=["organization", "membership", "issued_at"], name="acad_issued_doc_member_idx"),
        ),
        migrations.AddIndex(
            model_name="academicissueddocument",
            index=models.Index(fields=["status", "issued_at"], name="acad_issued_doc_status_idx"),
        ),
    ]
