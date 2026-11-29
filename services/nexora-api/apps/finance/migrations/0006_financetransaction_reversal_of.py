from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0005_merge_transaction_account_ownership"),
    ]

    operations = [
        migrations.AddField(
            model_name="financetransaction",
            name="reversal_of",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="reversal",
                to="finance.financetransaction",
            ),
        ),
    ]
