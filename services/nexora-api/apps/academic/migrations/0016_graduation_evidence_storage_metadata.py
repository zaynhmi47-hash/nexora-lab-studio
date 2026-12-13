from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0015_graduation_requirements_and_evidence"),
    ]

    operations = [
        migrations.AddField(
            model_name="academicgraduationrequirementevidence",
            name="storage_provider",
            field=models.CharField(blank=True, default="", max_length=24),
        ),
        migrations.AddField(
            model_name="academicgraduationrequirementevidence",
            name="evidence_filename",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="academicgraduationrequirementevidence",
            name="evidence_content_type",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="academicgraduationrequirementevidence",
            name="evidence_size_bytes",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="academicgraduationrequirementevidence",
            name="evidence_checksum",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
