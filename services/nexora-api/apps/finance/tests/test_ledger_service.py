from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.finance.models import (
    FinanceAccount,
    FinanceJournalEntry,
    FinanceJournalLine,
    FinanceLedgerAccount,
    FinanceTransaction,
)
from apps.finance.services import FinanceTransactionService
from apps.finance.services.reversal_service import FinanceReversalService
from apps.finance.services.transfer_service import FinanceTransferService
from apps.identity.models import NexoraUser
from apps.organizations.models import Organization


class FinanceLedgerPostingTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="ledger-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger wallet",
        )
        self.occurred_at = datetime(2026, 11, 29, 10, tzinfo=timezone.utc)

    def create_transaction(self, *, direction="income", key="ledger-tx-1"):
        return FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction=direction,
            amount_minor=25000,
            category="Sales",
            occurred_at=self.occurred_at,
            idempotency_key=key,
        )

    def test_income_transaction_posts_balanced_journal_automatically(self):
        transaction_record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=transaction_record)
        lines = list(entry.lines.select_related("ledger_account").order_by("line_number"))

        self.assertEqual(entry.status, FinanceJournalEntry.Status.POSTED)
        self.assertEqual(entry.debit_total_minor, 25000)
        self.assertEqual(entry.credit_total_minor, 25000)
        self.assertEqual(sum(line.debit_minor for line in lines), 25000)
        self.assertEqual(sum(line.credit_minor for line in lines), 25000)
        self.assertEqual(lines[0].ledger_account.account_type, FinanceLedgerAccount.AccountType.ASSET)
        self.assertEqual(lines[1].ledger_account.account_type, FinanceLedgerAccount.AccountType.INCOME)

    def test_expense_transaction_debits_expense_and_credits_asset(self):
        transaction_record = self.create_transaction(direction="expense", key="ledger-expense-1")
        entry = FinanceJournalEntry.objects.get(transaction=transaction_record)
        lines = list(entry.lines.select_related("ledger_account").order_by("line_number"))

        self.assertEqual(lines[0].ledger_account.account_type, FinanceLedgerAccount.AccountType.EXPENSE)
        self.assertEqual(lines[1].ledger_account.account_type, FinanceLedgerAccount.AccountType.ASSET)

    def test_idempotent_transaction_replay_does_not_duplicate_journal(self):
        first = self.create_transaction()
        replay = self.create_transaction()
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(FinanceJournalEntry.objects.filter(transaction=first).count(), 1)

    def test_posted_journal_and_lines_are_immutable(self):
        transaction_record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=transaction_record)
        entry.description = "attempted edit"
        with self.assertRaises(ValidationError):
            entry.save()
        line = entry.lines.first()
        line.memo = "attempted edit"
        with self.assertRaises(ValidationError):
            line.save()

    def test_transfer_creates_two_balanced_journals(self):
        destination = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger savings",
        )
        result = FinanceTransferService.create_transfer(
            source_account_id=self.account.pk,
            destination_account_id=destination.pk,
            actor=self.user,
            amount_minor=9000,
            occurred_at=self.occurred_at,
            idempotency_key="ledger-transfer-1",
        )
        entries = FinanceJournalEntry.objects.filter(
            transaction_id__in=[result["outgoing"].pk, result["incoming"].pk]
        )
        self.assertEqual(entries.count(), 2)
        self.assertTrue(all(entry.debit_total_minor == entry.credit_total_minor == 9000 for entry in entries))

    def test_reversal_posts_a_separate_balanced_journal(self):
        original = self.create_transaction()
        reversal = FinanceReversalService.reverse_transaction(
            transaction_id=original.pk,
            idempotency_key="ledger-reversal-1",
        )
        original_entry = FinanceJournalEntry.objects.get(transaction=original)
        reversal_entry = FinanceJournalEntry.objects.get(transaction=reversal)
        self.assertNotEqual(original_entry.pk, reversal_entry.pk)
        self.assertEqual(reversal_entry.status, FinanceJournalEntry.Status.POSTED)
        self.assertEqual(reversal_entry.debit_total_minor, reversal_entry.credit_total_minor)

    def test_legacy_organization_transaction_is_not_silently_journaled(self):
        organization = Organization.objects.create(name="Legacy Ledger Co", slug="legacy-ledger-co")
        legacy = FinanceTransactionService.create_transaction(
            organization=organization,
            direction="income",
            amount_minor=12000,
            category="Legacy",
            occurred_at=self.occurred_at,
        )
        self.assertFalse(FinanceJournalEntry.objects.filter(transaction=legacy).exists())
