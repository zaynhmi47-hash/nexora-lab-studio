import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0007_finance_ledger_journal"),
        ("identity", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="FinanceStatementImport",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("source_name", models.CharField(max_length=120)),
                ("external_account_ref", models.CharField(blank=True, max_length=120)),
                ("statement_start", models.DateField(blank=True, null=True)),
                ("statement_end", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("imported", "Imported"), ("reconciling", "Reconciling"), ("completed", "Completed")], db_index=True, default="imported", max_length=16)),
                ("imported_count", models.PositiveIntegerField(default=0)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="statement_imports", to="finance.financeaccount")),
            ],
            options={"db_table": "finance_statement_imports", "ordering": ("-created_at",)},
        ),
        migrations.CreateModel(
            name="FinanceStatementLine",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("external_id", models.CharField(blank=True, max_length=150)),
                ("transaction_date", models.DateTimeField(db_index=True)),
                ("direction", models.CharField(choices=[("income", "Income"), ("expense", "Expense")], max_length=8)),
                ("amount_minor", models.BigIntegerField()),
                ("currency", models.CharField(default="IDR", max_length=3)),
                ("description", models.CharField(blank=True, max_length=500)),
                ("reference", models.CharField(blank=True, max_length=150)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("matched", "Matched"), ("duplicate", "Duplicate"), ("ignored", "Ignored")], db_index=True, default="pending", max_length=12)),
                ("match_method", models.CharField(blank=True, choices=[("automatic", "Automatic"), ("manual", "Manual")], max_length=12)),
                ("matched_at", models.DateTimeField(blank=True, null=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="statement_lines", to="finance.financeaccount")),
                ("duplicate_of", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="duplicates", to="finance.financestatementline")),
                ("matched_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="finance_statement_matches", to="identity.nexorauser")),
                ("matched_transaction", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reconciled_statement_line", to="finance.financetransaction")),
                ("statement_import", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="lines", to="finance.financestatementimport")),
            ],
            options={"db_table": "finance_statement_lines", "ordering": ("transaction_date", "created_at")},
        ),
        migrations.CreateModel(
            name="FinanceReconciliationEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("event_type", models.CharField(choices=[("imported", "Imported"), ("auto_matched", "Automatically matched"), ("manually_matched", "Manually matched"), ("duplicate_detected", "Duplicate detected"), ("ignored", "Ignored")], max_length=24)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="finance_reconciliation_events", to="identity.nexorauser")),
                ("statement_line", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="finance.financestatementline")),
                ("transaction", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reconciliation_events", to="finance.financetransaction")),
            ],
            options={"db_table": "finance_reconciliation_events", "ordering": ("created_at",)},
        ),
        migrations.AddConstraint(
            model_name="financestatementline",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), models.Q(("external_id", ""), _negated=True)), fields=("account", "external_id"), name="finance_statement_external_id_unique"),
        ),
        migrations.AddConstraint(
            model_name="financestatementline",
            constraint=models.CheckConstraint(condition=models.Q(("amount_minor__gt", 0)), name="finance_statement_amount_positive"),
        ),
        migrations.AddConstraint(
            model_name="financestatementline",
            constraint=models.CheckConstraint(condition=models.Q(("currency", "IDR")), name="finance_statement_currency_idr"),
        ),
        migrations.AddIndex(
            model_name="financestatementline",
            index=models.Index(fields=["account", "status", "transaction_date"], name="finance_stmt_status_date_idx"),
        ),
    ]
