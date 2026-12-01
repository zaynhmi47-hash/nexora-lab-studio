from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0009_statement_import_cancelled"),
    ]

    operations = [
        migrations.AddField(
            model_name="financestatementimport",
            name="idempotency_key",
            field=models.CharField(blank=True, default="", max_length=128),
        ),
        migrations.AddField(
            model_name="financestatementimport",
            name="request_fingerprint",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddConstraint(
            model_name="financestatementimport",
            constraint=models.UniqueConstraint(
                condition=~Q(idempotency_key=""),
                fields=("account", "idempotency_key"),
                name="finance_stmt_account_idempotency_uniq",
            ),
        ),
    ]
