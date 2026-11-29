from datetime import date, datetime, timezone

from django.test import TestCase

from apps.finance.models import FinanceAccount, FinanceJournalEntry, FinanceLedgerAccount
from apps.finance.services.ledger_reporting_service import FinanceLedgerReportingService
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.identity.models import NexoraUser


class FinanceLedgerReportingServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="finance-reports@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Reporting account",
        )

    def create_transaction(self, *, direction, amount, day, key):
        return FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction=direction,
            amount_minor=amount,
            category="Service revenue" if direction == "income" else "Operating costs",
            occurred_at=datetime(2026, 11, day, 10, tzinfo=timezone.utc),
            idempotency_key=key,
        )

    def test_trial_balance_and_profit_loss_use_posted_journal_lines(self):
        self.create_transaction(direction="income", amount=150000, day=2, key="report-income-1")
        self.create_transaction(direction="income", amount=50000, day=12, key="report-income-2")
        self.create_transaction(direction="expense", amount=40000, day=18, key="report-expense-1")

        report = FinanceLedgerReportingService.build_reports(
            finance_account=self.account,
            start_date=date(2026, 11, 10),
            end_date=date(2026, 11, 30),
        )

        self.assertTrue(report["trial_balance"]["is_balanced"])
        self.assertEqual(
            report["trial_balance"]["total_debit_minor"],
            report["trial_balance"]["total_credit_minor"],
        )
        self.assertEqual(report["profit_loss"]["total_income_minor"], 50000)
        self.assertEqual(report["profit_loss"]["total_expense_minor"], 40000)
        self.assertEqual(report["profit_loss"]["net_profit_minor"], 10000)

    def test_empty_period_returns_zero_profit_and_loss_but_keeps_trial_balance(self):
        self.create_transaction(direction="income", amount=90000, day=3, key="report-income-3")

        report = FinanceLedgerReportingService.build_reports(
            finance_account=self.account,
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 30),
        )

        self.assertEqual(report["profit_loss"]["net_profit_minor"], 0)
        self.assertTrue(report["trial_balance"]["is_balanced"])
        self.assertGreater(report["trial_balance"]["total_debit_minor"], 0)

    def test_soft_deleted_journal_entry_is_excluded_from_report_totals(self):
        record = self.create_transaction(direction="income", amount=30000, day=8, key="report-income-4")
        entry = FinanceJournalEntry.objects.get(transaction=record)
        FinanceJournalEntry.objects.filter(pk=entry.pk).update(deleted_at=datetime(2026, 11, 29, tzinfo=timezone.utc))
        report = FinanceLedgerReportingService.build_reports(
            finance_account=self.account,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )
        self.assertTrue(report["trial_balance"]["is_balanced"])
        self.assertEqual(report["profit_loss"]["total_income_minor"], 0)
