from datetime import date
from unittest.mock import patch

from django.test import TestCase

from apps.finance.models import FinanceAccount, FinanceJournalLine
from apps.finance.services.financial_reports_service import FinanceFinancialReportsService
from apps.identity.models import NexoraUser


class MultiCurrencyFinancialReportTests(TestCase):
    def setUp(self):
        user = NexoraUser.objects.create(
            email="usd-reports@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=user,
            name="USD report account",
            currency="USD",
        )

    @patch.object(
        FinanceFinancialReportsService,
        "_journal_lines",
        return_value=FinanceJournalLine.objects.none(),
    )
    def test_all_financial_reports_return_the_accounts_currency(self, _journal_lines):
        income = FinanceFinancialReportsService.income_statement(
            account=self.account,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )
        balance = FinanceFinancialReportsService.balance_sheet(
            account=self.account,
            as_of=date(2026, 11, 30),
        )
        cash_flow = FinanceFinancialReportsService.cash_flow(
            account=self.account,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )

        self.assertEqual(income["currency"], "USD")
        self.assertEqual(balance["currency"], "USD")
        self.assertEqual(cash_flow["currency"], "USD")
