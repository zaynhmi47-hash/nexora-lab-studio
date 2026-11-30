from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0008_finance_statement_reconciliation"),
    ]

    operations = [
        migrations.AlterField(
            model_name="financestatementimport",
            name="status",
            field=models.CharField(
                choices=[
                    ("imported", "Imported"),
                    ("reconciling", "Reconciling"),
                    ("completed", "Completed"),
                    ("cancelled", "Cancelled"),
                ],
                db_index=True,
                default="imported",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="financereconciliationevent",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("imported", "Imported"),
                    ("auto_matched", "Automatically matched"),
                    ("manually_matched", "Manually matched"),
                    ("duplicate_detected", "Duplicate detected"),
                    ("ignored", "Ignored"),
                    ("batch_cancelled", "Import batch cancelled"),
                ],
                max_length=24,
            ),
        ),
    ]
