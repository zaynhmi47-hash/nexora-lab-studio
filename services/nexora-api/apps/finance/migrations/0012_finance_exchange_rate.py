import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0011_multi_currency_account_foundation"),
        ("identity", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="FinanceExchangeRate",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("base_currency", models.CharField(max_length=3)),
                ("quote_currency", models.CharField(max_length=3)),
                ("rate", models.DecimalField(decimal_places=12, max_digits=24)),
                ("observed_at", models.DateTimeField(db_index=True)),
                ("source", models.CharField(max_length=120)),
                ("reference", models.CharField(blank=True, max_length=180)),
                ("recorded_by", models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="recorded_finance_exchange_rates",
                    to="identity.nexorauser",
                )),
            ],
            options={
                "db_table": "finance_exchange_rates",
                "ordering": ("-observed_at", "-created_at"),
            },
        ),
        migrations.AddConstraint(
            model_name="financeexchangerate",
            constraint=models.CheckConstraint(
                condition=~models.Q(("base_currency", models.F("quote_currency"))),
                name="finance_fx_distinct_currencies",
            ),
        ),
        migrations.AddConstraint(
            model_name="financeexchangerate",
            constraint=models.CheckConstraint(
                condition=models.Q(("rate__gt", 0)),
                name="finance_fx_rate_positive",
            ),
        ),
        migrations.AddIndex(
            model_name="financeexchangerate",
            index=models.Index(
                fields=["base_currency", "quote_currency", "observed_at"],
                name="finance_fx_pair_time_idx",
            ),
        ),
    ]
