from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.test import TestCase

from apps.finance.models import FinanceAccount, FinanceJournalEntry, FinanceLedgerAccount, FinanceTransaction
from apps.finance.services.financial_reports_service import FinanceFinancialReportsService
from apps.finance.services.ledger_posting_service import FinanceLedgerPostingService
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.identity.models import NexoraUser


class FinanceLedgerPostingServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="ledger-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger cash",
        )
        self.occurred_at = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)

    def create_transaction(self, *, direction=FinanceTransaction.Direction.INCOME, key="ledger-income-001"):
        return FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction=direction,
            amount_minor=125000,
            category="Sales",
            occurred_at=self.occurred_at,
            idempotency_key=key,
        )

    def test_income_transaction_creates_balanced_immutable_journal(self):
        record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=record)
        totals = FinanceLedgerPostingService.validate_entry(entry)
        self.assertEqual(entry.status, FinanceJournalEntry.Status.POSTED)
        self.assertEqual(totals["debit_minor"], 125000)
        self.assertEqual(totals["credit_minor"], 125000)
        self.assertEqual(entry.lines.count(), 2)
        self.assertTrue(
            entry.lines.filter(ledger_account__account_type=FinanceLedgerAccount.AccountType.ASSET, debit_minor=125000).exists()
        )
        self.assertTrue(
            entry.lines.filter(ledger_account__account_type=FinanceLedgerAccount.AccountType.INCOME, credit_minor=125000).exists()
        )

    def test_expense_transaction_posts_expense_debit_and_asset_credit(self):
        record = self.create_transaction(direction=FinanceTransaction.Direction.EXPENSE, key="ledger-expense-001")
        entry = FinanceJournalEntry.objects.get(transaction=record)
        self.assertTrue(
            entry.lines.filter(ledger_account__account_type=FinanceLedgerAccount.AccountType.EXPENSE, debit_minor=125000).exists()
        )
        self.assertTrue(
            entry.lines.filter(ledger_account__account_type=FinanceLedgerAccount.AccountType.ASSET, credit_minor=125000).exists()
        )

    def test_posting_is_idempotent(self):
        record = self.create_transaction()
        first = FinanceLedgerPostingService.post_transaction(transaction_id=record.pk)
        second = FinanceLedgerPostingService.post_transaction(transaction_id=record.pk)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(FinanceJournalEntry.objects.filter(transaction=record).count(), 1)
        self.assertEqual(first.lines.count(), 2)

    def test_normal_balance_uses_account_type_convention(self):
        record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=record)
        asset = entry.lines.get(ledger_account__account_type=FinanceLedgerAccount.AccountType.ASSET).ledger_account
        income = entry.lines.get(ledger_account__account_type=FinanceLedgerAccount.AccountType.INCOME).ledger_account
        self.assertEqual(asset.journal_lines.aggregate(total=Sum("debit_minor"))["total"], 125000)
        self.assertEqual(income.journal_lines.aggregate(total=Sum("credit_minor"))["total"], 125000)

    def test_financial_statements_use_posted_journals(self):
        self.create_transaction()
        statement = FinanceFinancialReportsService.income_statement(
            account=self.account,
            start_date=self.occurred_at.date(),
            end_date=self.occurred_at.date(),
        )
        balance_sheet = FinanceFinancialReportsService.balance_sheet(
            account=self.account,
            as_of=self.occurred_at.date(),
        )
        cash_flow = FinanceFinancialReportsService.cash_flow(
            account=self.account,
            start_date=self.occurred_at.date(),
            end_date=self.occurred_at.date(),
        )
        self.assertEqual(statement["income_minor"], 125000)
        self.assertEqual(statement["expense_minor"], 0)
        self.assertEqual(statement["net_profit_minor"], 125000)
        self.assertEqual(balance_sheet["total_assets_minor"], 125000)
        self.assertEqual(balance_sheet["retained_earnings_minor"], 125000)
        self.assertTrue(balance_sheet["is_balanced"])
        self.assertEqual(cash_flow["net_cash_flow_minor"], 125000)

    def test_void_transaction_cannot_be_posted(self):
        record = self.create_transaction()
        record.status = FinanceTransaction.Status.VOID
        record.save(update_fields=["status", "updated_at"])
        with self.assertRaises(ValidationError):
            FinanceLedgerPostingService.post_transaction(transaction_id=record.pk)
