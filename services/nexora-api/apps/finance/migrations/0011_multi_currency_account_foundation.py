from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0010_statement_import_idempotency"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="financestatementline",
            name="finance_statement_currency_idr",
        ),
    ]
