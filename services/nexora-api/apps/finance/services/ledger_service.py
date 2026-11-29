from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.finance.models import (
    FinanceAccount,
    FinanceJournalEntry,
    FinanceJournalLine,
    FinanceLedgerAccount,
    FinanceTransaction,
)


class FinanceLedgerService:
    """Build immutable, balanced journals from posted account transactions."""

    @staticmethod
    def _ledger_account(*, finance_account, account_type, name, is_system=False):
        ledger_account, _ = FinanceLedgerAccount.objects.get_or_create(
            finance_account=finance_account,
            account_type=account_type,
            name=name,
            defaults={"is_system": is_system},
        )
        return ledger_account

    @staticmethod
    @transaction.atomic
    def post_transaction(*, transaction_record: FinanceTransaction):
        # Serialize journal creation for the same source transaction. The
        # OneToOne constraint remains the final database-level duplicate guard.
        transaction_record = (
            FinanceTransaction.objects.select_for_update()
            .select_related("account")
            .get(pk=transaction_record.pk)
        )
        if transaction_record.status != FinanceTransaction.Status.POSTED:
            raise ValidationError("Only posted transactions can create ledger journals.")
        if transaction_record.account_id is None:
            # Legacy organization-only records predate personal/business account ledgers.
            return None

        existing = FinanceJournalEntry.objects.filter(transaction_id=transaction_record.pk).first()
        if existing is not None:
            if existing.status != FinanceJournalEntry.Status.POSTED:
                raise ValidationError("An incomplete journal exists and requires controlled repair.")
            return existing

        finance_account = transaction_record.account
        if finance_account.currency != transaction_record.currency:
            raise ValidationError("Transaction currency must match its finance account.")
        if transaction_record.amount_minor <= 0:
            raise ValidationError("Journal amount must be greater than zero.")

        primary_type = (
            FinanceLedgerAccount.AccountType.LIABILITY
            if finance_account.account_type == FinanceAccount.AccountType.CREDIT_CARD
            else FinanceLedgerAccount.AccountType.ASSET
        )
        primary_name = "Credit card payable" if primary_type == FinanceLedgerAccount.AccountType.LIABILITY else "Cash and bank"
        primary = FinanceLedgerService._ledger_account(
            finance_account=finance_account,
            account_type=primary_type,
            name=primary_name,
            is_system=True,
        )

        is_transfer = transaction_record.metadata.get("transfer_type") == "internal"
        if is_transfer:
            counterpart = FinanceLedgerService._ledger_account(
                finance_account=finance_account,
                account_type=FinanceLedgerAccount.AccountType.CLEARING,
                name="Internal transfers clearing",
                is_system=True,
            )
            if transaction_record.direction == FinanceTransaction.Direction.INCOME:
                debit_account, credit_account = primary, counterpart
            else:
                debit_account, credit_account = counterpart, primary
        else:
            if transaction_record.direction == FinanceTransaction.Direction.INCOME:
                counterpart_type = FinanceLedgerAccount.AccountType.INCOME
                debit_account = primary
            else:
                counterpart_type = FinanceLedgerAccount.AccountType.EXPENSE
                credit_account = primary
            counterpart = FinanceLedgerService._ledger_account(
                finance_account=finance_account,
                account_type=counterpart_type,
                name=transaction_record.category.strip() or "Uncategorized",
                is_system=False,
            )
            if transaction_record.direction == FinanceTransaction.Direction.INCOME:
                credit_account = counterpart
            else:
                debit_account = counterpart

        amount = transaction_record.amount_minor
        entry = FinanceJournalEntry(
            transaction=transaction_record,
            finance_account=finance_account,
            entry_date=transaction_record.occurred_at.date(),
            description=transaction_record.description or transaction_record.category,
            debit_total_minor=amount,
            credit_total_minor=amount,
            status=FinanceJournalEntry.Status.DRAFT,
        )
        entry.save()
        FinanceJournalLine.objects.create(
            entry=entry,
            ledger_account=debit_account,
            line_number=1,
            debit_minor=amount,
            credit_minor=0,
            memo=transaction_record.category,
        )
        FinanceJournalLine.objects.create(
            entry=entry,
            ledger_account=credit_account,
            line_number=2,
            debit_minor=0,
            credit_minor=amount,
            memo=transaction_record.category,
        )
        debit_total = sum(line.debit_minor for line in entry.lines.all())
        credit_total = sum(line.credit_minor for line in entry.lines.all())
        if debit_total != credit_total or debit_total != amount:
            raise ValidationError("Journal is not balanced; posting has been cancelled.")

        entry.status = FinanceJournalEntry.Status.POSTED
        entry.posted_at = timezone.now()
        entry.save(update_fields=["status", "posted_at", "updated_at"])
        return entry
