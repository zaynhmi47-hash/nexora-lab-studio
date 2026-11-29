import uuid

import django.db.models.deletion
from django.db import migrations, models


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
                ("code", models.CharField(max_length=32)),
                ("name", models.CharField(max_length=120)),
                ("account_type", models.CharField(choices=[("asset", "Asset"), ("liability", "Liability"), ("equity", "Equity"), ("income", "Income"), ("expense", "Expense")], max_length=12)),
                ("is_system", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="ledger_accounts", to="finance.financeaccount")),
            ],
            options={"db_table": "finance_ledger_accounts", "ordering": ("code", "name")},
        ),
        migrations.CreateModel(
            name="FinanceJournalEntry",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("posted", "Posted")], db_index=True, default="draft", max_length=8)),
                ("description", models.CharField(blank=True, max_length=500)),
                ("posted_at", models.DateTimeField(blank=True, null=True)),
                ("transaction", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="journal_entry", to="finance.financetransaction")),
            ],
            options={"db_table": "finance_journal_entries", "ordering": ("-posted_at", "-created_at")},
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
            model_name="financeledgeraccount",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("account", "code"), name="finance_ledger_code_unique"),
        ),
        migrations.AddIndex(
            model_name="financeledgeraccount",
            index=models.Index(fields=["account", "account_type", "is_active"], name="finance_ledger_type_idx"),
        ),
        migrations.AddIndex(
            model_name="financejournalentry",
            index=models.Index(fields=["status", "posted_at"], name="finance_journal_status_idx"),
        ),
        migrations.AddConstraint(
            model_name="financejournalline",
            constraint=models.UniqueConstraint(fields=("entry", "line_number"), name="finance_journal_line_number_unique"),
        ),
        migrations.AddConstraint(
            model_name="financejournalline",
            constraint=models.CheckConstraint(
                condition=(models.Q(("debit_minor__gt", 0), ("credit_minor", 0)) | models.Q(("credit_minor__gt", 0), ("debit_minor", 0))),
                name="finance_journal_line_one_side",
            ),
        ),
    ]
