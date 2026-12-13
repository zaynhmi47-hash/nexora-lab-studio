from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0013_academic_graduation_decisions"),
    ]

    operations = [
        migrations.AlterField(
            model_name="academicissueddocument",
            name="document_type",
            field=models.CharField(
                choices=[
                    ("transcript", "Official transcript"),
                    ("graduation_certificate", "Institutional graduation certificate"),
                    ("student_status_letter", "Student status letter"),
                ],
                max_length=24,
            ),
        ),
    ]
