import uuid

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


def backfill_posted_account_transactions(apps, schema_editor):
    FinanceAccount = apps.get_model("finance", "FinanceAccount")
    FinanceTransaction = apps.get_model("finance", "FinanceTransaction")
    LedgerAccount = apps.get_model("finance", "FinanceLedgerAccount")
    JournalEntry = apps.get_model("finance", "FinanceJournalEntry")
    JournalLine = apps.get_model("finance", "FinanceJournalLine")

    for transaction_record in FinanceTransaction.objects.filter(
        account__isnull=False,
        status="posted",
    ).select_related("account").iterator():
        account = transaction_record.account
        primary_type = "liability" if account.account_type == "credit_card" else "asset"
        primary_name = "Credit card payable" if primary_type == "liability" else "Cash and bank"
        primary, _ = LedgerAccount.objects.get_or_create(
            finance_account_id=account.pk,
            account_type=primary_type,
            name=primary_name,
            defaults={"is_system": True},
        )

        is_transfer = transaction_record.metadata.get("transfer_type") == "internal"
        if is_transfer:
            counterpart, _ = LedgerAccount.objects.get_or_create(
                finance_account_id=account.pk,
                account_type="clearing",
                name="Internal transfers clearing",
                defaults={"is_system": True},
            )
            category_type = "clearing"
        else:
            category_type = "income" if transaction_record.direction == "income" else "expense"
            counterpart, _ = LedgerAccount.objects.get_or_create(
                finance_account_id=account.pk,
                account_type=category_type,
                name=transaction_record.category,
                defaults={"is_system": False},
            )

        entry, created = JournalEntry.objects.get_or_create(
            transaction_id=transaction_record.pk,
            defaults={
                "finance_account_id": account.pk,
                "entry_date": transaction_record.occurred_at.date(),
                "description": transaction_record.description or transaction_record.category,
                "debit_total_minor": transaction_record.amount_minor,
                "credit_total_minor": transaction_record.amount_minor,
                "status": "posted",
                "posted_at": transaction_record.created_at,
            },
        )
        if not created:
            continue

        if is_transfer:
            debit_account, credit_account = (
                (primary, counterpart)
                if transaction_record.direction == "income"
                else (counterpart, primary)
            )
        elif transaction_record.direction == "income":
            debit_account, credit_account = primary, counterpart
        else:
            debit_account, credit_account = counterpart, primary

        JournalLine.objects.create(
            entry_id=entry.pk,
            ledger_account_id=debit_account.pk,
            line_number=1,
            debit_minor=transaction_record.amount_minor,
            credit_minor=0,
            memo=transaction_record.category,
        )
        JournalLine.objects.create(
            entry_id=entry.pk,
            ledger_account_id=credit_account.pk,
            line_number=2,
            debit_minor=0,
            credit_minor=transaction_record.amount_minor,
            memo=transaction_record.category,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0006_financetransaction_reversal_of"),
    ]

    operations = [
        migrations.CreateModel(
            name="FinanceLedgerAccount",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("account_type", models.CharField(choices=[("asset", "Asset"), ("liability", "Liability"), ("income", "Income"), ("expense", "Expense"), ("clearing", "Clearing")], max_length=12)),
                ("name", models.CharField(max_length=100)),
                ("is_system", models.BooleanField(default=False)),
                ("finance_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="ledger_accounts", to="finance.financeaccount")),
            ],
            options={"db_table": "finance_ledger_accounts", "ordering": ("account_type", "name")},
        ),
        migrations.AddConstraint(
            model_name="financeledgeraccount",
            constraint=models.UniqueConstraint(condition=Q(deleted_at__isnull=True), fields=("finance_account", "account_type", "name"), name="finance_ledger_account_name_unique"),
        ),
        migrations.AddIndex(
            model_name="financeledgeraccount",
            index=models.Index(fields=["finance_account", "account_type"], name="finance_ledger_type_idx"),
        ),
        migrations.CreateModel(
            name="FinanceJournalEntry",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("entry_date", models.DateField()),
                ("description", models.CharField(blank=True, max_length=500)),
                ("debit_total_minor", models.BigIntegerField()),
                ("credit_total_minor", models.BigIntegerField()),
                ("status", models.CharField(choices=[("draft", "Draft"), ("posted", "Posted")], db_index=True, default="draft", max_length=8)),
                ("posted_at", models.DateTimeField(blank=True, null=True)),
                ("finance_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="journal_entries", to="finance.financeaccount")),
                ("transaction", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="journal_entry", to="finance.financetransaction")),
            ],
            options={"db_table": "finance_journal_entries", "ordering": ("-entry_date", "-created_at")},
        ),
        migrations.AddConstraint(
            model_name="financejournalentry",
            constraint=models.CheckConstraint(condition=Q(debit_total_minor__gt=0) & Q(debit_total_minor=models.F("credit_total_minor")), name="finance_journal_totals_balanced"),
        ),
        migrations.AddIndex(
            model_name="financejournalentry",
            index=models.Index(fields=["finance_account", "entry_date"], name="finance_journal_acct_date_idx"),
        ),
        migrations.CreateModel(
            name="FinanceJournalLine",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("line_number", models.PositiveSmallIntegerField()),
                ("debit_minor", models.BigIntegerField(default=0)),
                ("credit_minor", models.BigIntegerField(default=0)),
                ("memo", models.CharField(blank=True, max_length=250)),
                ("entry", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="lines", to="finance.financejournalentry")),
                ("ledger_account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="journal_lines", to="finance.financeledgeraccount")),
            ],
            options={"db_table": "finance_journal_lines", "ordering": ("line_number",)},
        ),
        migrations.AddConstraint(
            model_name="financejournalline",
            constraint=models.UniqueConstraint(fields=("entry", "line_number"), name="finance_journal_line_number_unique"),
        ),
        migrations.AddConstraint(
            model_name="financejournalline",
            constraint=models.CheckConstraint(condition=((Q(debit_minor__gt=0) & Q(credit_minor=0)) | (Q(credit_minor__gt=0) & Q(debit_minor=0))), name="finance_journal_line_one_side_positive"),
        ),
        migrations.RunPython(backfill_posted_account_transactions, migrations.RunPython.noop),
    ]
