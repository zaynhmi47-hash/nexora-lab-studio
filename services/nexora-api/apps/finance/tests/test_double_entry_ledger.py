from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.finance.models import (
    FinanceAccount,
    FinanceJournalEntry,
    FinanceLedgerAccount,
    FinanceTransaction,
)
from apps.finance.services.reversal_service import FinanceReversalService
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.finance.services.transfer_service import FinanceTransferService
from apps.identity.models import NexoraUser


class FinanceDoubleEntryLedgerTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="ledger-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.cash = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger cash",
        )
        self.savings = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger savings",
        )
        self.occurred_at = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)

    def create_transaction(self, *, direction="income", key="ledger-entry-001", **overrides):
        payload = {
            "owner_user": self.user,
            "account": self.cash,
            "direction": direction,
            "amount_minor": 125000,
            "category": "Salary" if direction == "income" else "Supplies",
            "occurred_at": self.occurred_at,
            "idempotency_key": key,
        }
        payload.update(overrides)
        return FinanceTransactionService.create_transaction(**payload)

    def assert_balanced(self, entry):
        lines = list(entry.lines.select_related("ledger_account").order_by("line_number"))
        self.assertEqual(len(lines), 2)
        self.assertEqual(sum(line.debit_minor for line in lines), entry.debit_total_minor)
        self.assertEqual(sum(line.credit_minor for line in lines), entry.credit_total_minor)
        self.assertEqual(entry.debit_total_minor, entry.credit_total_minor)
        self.assertTrue(all(line.ledger_account.finance_account_id == entry.finance_account_id for line in lines))
        return lines

    def test_income_posts_debit_asset_and_credit_income(self):
        transaction_record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=transaction_record)
        debit, credit = self.assert_balanced(entry)
        self.assertEqual(debit.ledger_account.account_type, FinanceLedgerAccount.AccountType.ASSET)
        self.assertEqual(credit.ledger_account.account_type, FinanceLedgerAccount.AccountType.INCOME)
        self.assertEqual(entry.status, FinanceJournalEntry.Status.POSTED)

    def test_expense_posts_debit_expense_and_credit_asset(self):
        transaction_record = self.create_transaction(
            direction=FinanceTransaction.Direction.EXPENSE,
            key="ledger-expense-001",
        )
        entry = FinanceJournalEntry.objects.get(transaction=transaction_record)
        debit, credit = self.assert_balanced(entry)
        self.assertEqual(debit.ledger_account.account_type, FinanceLedgerAccount.AccountType.EXPENSE)
        self.assertEqual(credit.ledger_account.account_type, FinanceLedgerAccount.AccountType.ASSET)

    def test_idempotent_transaction_retry_does_not_duplicate_journal(self):
        first = self.create_transaction()
        replay = self.create_transaction()
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(FinanceJournalEntry.objects.filter(transaction=first).count(), 1)

    def test_internal_transfer_uses_clearing_account_and_posts_both_journals(self):
        transfer = FinanceTransferService.create_transfer(
            source_account_id=self.cash.pk,
            destination_account_id=self.savings.pk,
            actor=self.user,
            amount_minor=50000,
            occurred_at=self.occurred_at,
            idempotency_key="ledger-transfer-001",
        )
        outgoing_entry = FinanceJournalEntry.objects.get(transaction=transfer["outgoing"])
        incoming_entry = FinanceJournalEntry.objects.get(transaction=transfer["incoming"])
        outgoing_lines = self.assert_balanced(outgoing_entry)
        incoming_lines = self.assert_balanced(incoming_entry)
        self.assertEqual(outgoing_lines[0].ledger_account.account_type, FinanceLedgerAccount.AccountType.CLEARING)
        self.assertEqual(incoming_lines[1].ledger_account.account_type, FinanceLedgerAccount.AccountType.CLEARING)

    def test_single_reversal_posts_opposite_journal_without_mutating_original(self):
        original = self.create_transaction()
        original_entry = FinanceJournalEntry.objects.get(transaction=original)
        reversal = FinanceReversalService.reverse_transaction(
            transaction_id=original.pk,
            idempotency_key="ledger-reversal-001",
        )
        reversal_entry = FinanceJournalEntry.objects.get(transaction=reversal)
        self.assert_balanced(original_entry)
        reversal_lines = self.assert_balanced(reversal_entry)
        self.assertEqual(reversal.direction, FinanceTransaction.Direction.EXPENSE)
        self.assertEqual(reversal_lines[0].ledger_account.account_type, FinanceLedgerAccount.AccountType.EXPENSE)
        self.assertEqual(reversal_lines[1].ledger_account.account_type, FinanceLedgerAccount.AccountType.ASSET)

    def test_paired_transfer_reversal_posts_two_balanced_journals(self):
        transfer = FinanceTransferService.create_transfer(
            source_account_id=self.cash.pk,
            destination_account_id=self.savings.pk,
            actor=self.user,
            amount_minor=50000,
            occurred_at=self.occurred_at,
            idempotency_key="ledger-transfer-002",
        )
        reversed_pair = FinanceReversalService.reverse_transfer(
            transaction_id=transfer["outgoing"].pk,
            actor=self.user,
            idempotency_key="ledger-transfer-reversal-001",
        )
        for record in (reversed_pair["outgoing"], reversed_pair["incoming"]):
            entry = FinanceJournalEntry.objects.get(transaction=record)
            self.assert_balanced(entry)
        self.assertEqual(
            FinanceJournalEntry.objects.filter(
                transaction__metadata__transfer_action="reversal",
            ).count(),
            2,
        )

    def test_credit_card_expense_credits_liability_account(self):
        card = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Ledger card",
            account_type=FinanceAccount.AccountType.CREDIT_CARD,
        )
        record = self.create_transaction(
            direction=FinanceTransaction.Direction.EXPENSE,
            key="ledger-card-expense-001",
            account=card,
            category="Online purchase",
        )
        entry = FinanceJournalEntry.objects.get(transaction=record)
        debit, credit = self.assert_balanced(entry)
        self.assertEqual(debit.ledger_account.account_type, FinanceLedgerAccount.AccountType.EXPENSE)
        self.assertEqual(credit.ledger_account.account_type, FinanceLedgerAccount.AccountType.LIABILITY)

    def test_journal_must_reference_the_transaction_finance_account(self):
        record = self.create_transaction()
        entry = FinanceJournalEntry(
            transaction=record,
            finance_account=self.savings,
            entry_date=self.occurred_at.date(),
            description="Invalid cross-account journal",
            debit_total_minor=record.amount_minor,
            credit_total_minor=record.amount_minor,
        )
        with self.assertRaises(ValidationError):
            entry.save()

    def test_posted_journal_entry_and_lines_are_immutable(self):
        record = self.create_transaction()
        entry = FinanceJournalEntry.objects.get(transaction=record)
        entry.description = "Attempted edit"
        with self.assertRaises(ValidationError):
            entry.save()
        line = entry.lines.first()
        line.memo = "Attempted edit"
        with self.assertRaises(ValidationError):
            line.save()

    def test_legacy_transaction_without_account_is_not_misassigned_to_personal_ledger(self):
        # Legacy organization-only rows remain supported by the pre-ledger API contract.
        from apps.organizations.models import Organization

        organization = Organization.objects.create(name="Ledger legacy", slug="ledger-legacy")
        record = FinanceTransactionService.create_transaction(
            organization=organization,
            direction=FinanceTransaction.Direction.INCOME,
            amount_minor=10000,
            category="Legacy revenue",
            occurred_at=self.occurred_at,
        )
        self.assertIsNone(FinanceJournalEntry.objects.filter(transaction=record).first())
