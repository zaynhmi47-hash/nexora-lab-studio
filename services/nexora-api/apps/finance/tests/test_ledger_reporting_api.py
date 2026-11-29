from datetime import datetime, timezone

from rest_framework.test import APIRequestFactory, force_authenticate
from django.test import TestCase

from apps.finance.api.ledger_reporting_views import FinanceAccountLedgerReportsAPIView
from apps.finance.models import FinanceAccount
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.identity.models import NexoraUser


class FinanceAccountLedgerReportsApiTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="finance-report-api@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="finance-report-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Report API account",
        )
        FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction="income",
            amount_minor=75000,
            category="Contract",
            occurred_at=datetime(2026, 11, 10, 10, tzinfo=timezone.utc),
            idempotency_key="report-api-income-1",
        )
        self.view = FinanceAccountLedgerReportsAPIView.as_view()
        self.factory = APIRequestFactory()

    def test_owner_can_read_trial_balance_and_profit_loss(self):
        request = self.factory.get(
            f"/api/v1/finance/accounts/{self.account.pk}/reports/",
            {"start_date": "2026-11-01", "end_date": "2026-11-30"},
        )
        force_authenticate(request, user=self.user)

        response = self.view(request, account_id=self.account.pk)

        self.assertEqual(response.status_code, 200)
        report = response.data["data"]
        self.assertTrue(report["trial_balance"]["is_balanced"])
        self.assertEqual(report["profit_loss"]["total_income_minor"], 75000)

    def test_other_user_cannot_read_personal_financial_reports(self):
        request = self.factory.get(
            f"/api/v1/finance/accounts/{self.account.pk}/reports/",
            {"start_date": "2026-11-01", "end_date": "2026-11-30"},
        )
        force_authenticate(request, user=self.other_user)

        response = self.view(request, account_id=self.account.pk)

        self.assertEqual(response.status_code, 403)

    def test_invalid_date_range_is_rejected(self):
        request = self.factory.get(
            f"/api/v1/finance/accounts/{self.account.pk}/reports/",
            {"start_date": "2026-12-01", "end_date": "2026-11-01"},
        )
        force_authenticate(request, user=self.user)

        response = self.view(request, account_id=self.account.pk)

        self.assertEqual(response.status_code, 400)
