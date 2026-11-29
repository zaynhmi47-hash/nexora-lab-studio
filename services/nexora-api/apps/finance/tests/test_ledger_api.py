from datetime import datetime, timezone

from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.finance.api.ledger_views import FinanceAccountLedgerAPIView
from apps.finance.models import FinanceAccount, FinanceJournalEntry
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.identity.models import NexoraUser


class FinanceAccountLedgerApiTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="ledger-api-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="ledger-api-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="API ledger wallet",
        )
        self.transaction = FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction="income",
            amount_minor=45000,
            category="Consulting",
            occurred_at=datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            idempotency_key="ledger-api-entry-1",
        )
        self.factory = APIRequestFactory()
        self.view = FinanceAccountLedgerAPIView.as_view()

    def test_owner_can_read_chart_of_accounts_and_journal_lines(self):
        request = self.factory.get(f"/api/v1/finance/accounts/{self.account.pk}/ledger/")
        force_authenticate(request, user=self.user)

        response = self.view(request, account_id=self.account.pk)

        self.assertEqual(response.status_code, 200)
        payload = response.data["data"]
        self.assertGreaterEqual(len(payload["accounts"]), 2)
        self.assertEqual(len(payload["entries"]), 1)
        self.assertEqual(payload["entries"][0]["transaction_id"], str(self.transaction.pk))
        self.assertEqual(len(payload["entries"][0]["lines"]), 2)
        self.assertEqual(payload["entries"][0]["debit_total_minor"], payload["entries"][0]["credit_total_minor"])
        self.assertTrue(FinanceJournalEntry.objects.filter(transaction=self.transaction).exists())

    def test_other_user_cannot_read_personal_ledger(self):
        request = self.factory.get(f"/api/v1/finance/accounts/{self.account.pk}/ledger/")
        force_authenticate(request, user=self.other_user)

        response = self.view(request, account_id=self.account.pk)

        self.assertEqual(response.status_code, 403)
