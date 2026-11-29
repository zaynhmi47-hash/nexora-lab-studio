import django.core.validators
import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0002_financeaccount"),
        ("identity", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="financetransaction",
            name="organization",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name="finance_transactions", to="organizations.organization",
            ),
        ),
        migrations.AddField(
            model_name="financetransaction",
            name="owner_user",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="personal_finance_transactions", to="identity.nexorauser",
            ),
        ),
        migrations.AddField(
            model_name="financetransaction",
            name="account",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="transactions", to="finance.financeaccount",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="financetransaction",
            name="finance_tx_org_idempotency_unique",
        ),
        migrations.AddConstraint(
            model_name="financetransaction",
            constraint=models.CheckConstraint(
                condition=(
                    Q(account__isnull=True, owner_user__isnull=True, organization__isnull=False)
                    | Q(account__isnull=False, owner_user__isnull=False, organization__isnull=True)
                    | Q(account__isnull=False, owner_user__isnull=True, organization__isnull=False)
                ),
                name="finance_tx_valid_ownership",
            ),
        ),
        migrations.AddConstraint(
            model_name="financetransaction",
            constraint=models.UniqueConstraint(
                fields=("organization", "idempotency_key"),
                condition=Q(deleted_at__isnull=True) & ~Q(idempotency_key="") & Q(organization__isnull=False),
                name="finance_tx_org_idempotency_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="financetransaction",
            constraint=models.UniqueConstraint(
                fields=("owner_user", "idempotency_key"),
                condition=Q(deleted_at__isnull=True) & ~Q(idempotency_key="") & Q(owner_user__isnull=False),
                name="finance_tx_user_idempotency_unique",
            ),
        ),
        migrations.AddIndex(
            model_name="financetransaction",
            index=models.Index(fields=["owner_user", "occurred_at"], name="finance_tx_user_occurred_idx"),
        ),
        migrations.AddIndex(
            model_name="financetransaction",
            index=models.Index(fields=["account", "occurred_at"], name="finance_tx_account_date_idx"),
        ),
    ]
