import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0012_finance_exchange_rate"),
    ]

    operations = [
        migrations.AddField(
            model_name="financeexchangerate",
            name="account",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="exchange_rate_snapshots",
                to="finance.financeaccount",
            ),
        ),
        migrations.AddIndex(
            model_name="financeexchangerate",
            index=models.Index(
                fields=["account", "base_currency", "quote_currency", "observed_at"],
                name="finance_fx_acct_pair_idx",
            ),
        ),
    ]
