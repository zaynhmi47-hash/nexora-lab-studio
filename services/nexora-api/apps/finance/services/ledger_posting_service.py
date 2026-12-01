from __future__ import annotations

import hashlib
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.finance.models import (
    FinanceJournalEntry,
    FinanceJournalLine,
    FinanceLedgerAccount,
    FinanceTransaction,
)


class FinanceLedgerPostingService:
    """Create immutable, balanced double-entry journals for posted account transactions."""

    @staticmethod
    def _category_code(category: str, account_type: str) -> str:
        normalized = re.sub(r"[^A-Z0-9]+", "-", category.upper()).strip("-")[:16] or "GENERAL"
        digest = hashlib.sha256(category.casefold().encode("utf-8")).hexdigest()[:8].upper()
        prefix = "INC" if account_type == FinanceLedgerAccount.AccountType.INCOME else "EXP"
        return f"{prefix}-{normalized}-{digest}"[:32]

    @classmethod
    def _ledger_account(cls, *, account, code, name, account_type):
        ledger, _ = FinanceLedgerAccount.objects.get_or_create(
            account=account,
            code=code,
            defaults={"name": name, "account_type": account_type, "is_system": True},
        )
        if ledger.account_type != account_type:
            raise ValidationError("A ledger account code is already assigned to a different account type.")
        if not ledger.is_active:
            raise ValidationError("The required ledger account is inactive.")
        return ledger

    @classmethod
    def ensure_system_accounts(cls, *, account):
        return {
            "asset": cls._ledger_account(
                account=account, code="1000-CASH", name="Cash and bank",
                account_type=FinanceLedgerAccount.AccountType.ASSET,
            ),
            "clearing": cls._ledger_account(
                account=account, code="1090-TRANSFER-CLEARING", name="Internal transfer clearing",
                account_type=FinanceLedgerAccount.AccountType.ASSET,
            ),
        }

    @classmethod
    @transaction.atomic
    def post_transaction(cls, *, transaction_id):
        record = (
            FinanceTransaction.objects.select_for_update()
            .select_related("account")
            .get(pk=transaction_id)
        )
        if record.status != FinanceTransaction.Status.POSTED:
            raise ValidationError("Only posted transactions can generate ledger journals.")
        if record.account_id is None:
            # Organization-only legacy records remain outside the account ledger until migrated.
            return None

        existing = FinanceJournalEntry.objects.filter(transaction=record).first()
        if existing is not None:
            if existing.status != FinanceJournalEntry.Status.POSTED:
                raise ValidationError("An existing journal is not posted; manual reconciliation is required.")
            cls.validate_entry(existing)
            return existing

        system = cls.ensure_system_accounts(account=record.account)
        transfer_type = record.metadata.get("transfer_type")
        if transfer_type == "internal":
            counterpart = system["clearing"]
            is_outgoing = record.metadata.get("leg") == "outgoing"
            if record.metadata.get("leg") not in {"outgoing", "incoming"}:
                raise ValidationError("Internal transfer journal requires a valid transfer leg.")
            debit_account, credit_account = (
                (counterpart, system["asset"]) if is_outgoing
                else (system["asset"], counterpart)
            )
            description = f"Internal transfer {record.metadata.get('transfer_reference', '')}".strip()
        else:
            if record.direction == FinanceTransaction.Direction.INCOME:
                category = cls._ledger_account(
                    account=record.account,
                    code=cls._category_code(record.category, FinanceLedgerAccount.AccountType.INCOME),
                    name=record.category,
                    account_type=FinanceLedgerAccount.AccountType.INCOME,
                )
                debit_account, credit_account = system["asset"], category
            elif record.direction == FinanceTransaction.Direction.EXPENSE:
                category = cls._ledger_account(
                    account=record.account,
                    code=cls._category_code(record.category, FinanceLedgerAccount.AccountType.EXPENSE),
                    name=record.category,
                    account_type=FinanceLedgerAccount.AccountType.EXPENSE,
                )
                debit_account, credit_account = category, system["asset"]
            else:
                raise ValidationError("Unsupported transaction direction.")
            description = record.description or f"{record.direction.title()}: {record.category}"

        entry = FinanceJournalEntry.objects.create(
            transaction=record,
            status=FinanceJournalEntry.Status.DRAFT,
            description=description[:500],
        )
        FinanceJournalLine.objects.create(
            entry=entry, ledger_account=debit_account, line_number=1,
            debit_minor=record.amount_minor, credit_minor=0, memo=description[:250],
        )
        FinanceJournalLine.objects.create(
            entry=entry, ledger_account=credit_account, line_number=2,
            debit_minor=0, credit_minor=record.amount_minor, memo=description[:250],
        )
        cls.validate_entry(entry)
        entry.status = FinanceJournalEntry.Status.POSTED
        entry.posted_at = timezone.now()
        entry.save(update_fields=["status", "posted_at", "updated_at"])
        return entry

    @staticmethod
    def validate_entry(entry):
        lines = list(entry.lines.select_related("ledger_account").all())
        if len(lines) < 2:
            raise ValidationError("A journal must contain at least two lines.")
        if any(line.debit_minor < 0 or line.credit_minor < 0 for line in lines):
            raise ValidationError("Journal amounts cannot be negative.")
        if any((line.debit_minor > 0) == (line.credit_minor > 0) for line in lines):
            raise ValidationError("Each journal line must contain exactly one positive debit or credit.")
        if any(line.ledger_account.account_id != entry.transaction.account_id for line in lines):
            raise ValidationError("Journal lines must belong to the transaction's finance account.")
        debit_total = sum(line.debit_minor for line in lines)
        credit_total = sum(line.credit_minor for line in lines)
        if debit_total <= 0 or debit_total != credit_total:
            raise ValidationError("Journal is not balanced.")
        return {"debit_minor": debit_total, "credit_minor": credit_total}
