from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.core.exceptions import ConflictException, ValidationException
from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services.ledger_posting_service import FinanceLedgerPostingService


class FinanceTransactionService:
    @staticmethod
    def _ensure_ledger_journal(record: FinanceTransaction) -> None:
        if record.status == FinanceTransaction.Status.POSTED and record.account_id:
            FinanceLedgerPostingService.post_transaction(transaction_id=record.pk)

    @staticmethod
    def _owner_filter(*, organization=None, owner_user=None):
        if (organization is None) == (owner_user is None):
            raise ValidationException("Exactly one transaction owner must be supplied.")
        return {"organization": organization} if organization is not None else {"owner_user": owner_user}

    @staticmethod
    def _get_idempotent_replay(*, existing: FinanceTransaction, direction: str, amount_minor: int,
                               category: str, occurred_at, currency: str, description: str,
                               reference: str, metadata: dict | None, account=None) -> FinanceTransaction:
        requested = {
            "direction": direction, "amount_minor": amount_minor, "category": category,
            "occurred_at": occurred_at, "currency": currency, "description": description,
            "reference": reference, "metadata": {} if metadata is None else metadata,
            "account_id": account.pk if account is not None else None,
        }
        persisted = {field: getattr(existing, field) for field in requested}
        if persisted != requested:
            raise ConflictException("This idempotency key was already used with a different transaction payload.")
        return existing

    @staticmethod
    @transaction.atomic
    def create_transaction(*, direction: str, amount_minor: int, category: str, occurred_at,
                           organization=None, owner_user=None, account: FinanceAccount | None = None,
                           currency: str | None = None, description: str = "", reference: str = "",
                           idempotency_key: str = "", metadata: dict | None = None) -> FinanceTransaction:
        owner = FinanceTransactionService._owner_filter(organization=organization, owner_user=owner_user)
        if currency is None:
            currency = account.currency if account is not None else "IDR"
        if account is not None:
            if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
                if owner_user is None or account.owner_user_id != owner_user.pk or organization is not None:
                    raise ValidationException("The selected account does not belong to this personal owner.")
            elif account.ownership_type == FinanceAccount.OwnershipType.BUSINESS:
                if organization is None or account.organization_id != organization.pk or owner_user is not None:
                    raise ValidationException("The selected account does not belong to this organization.")
            if account.status != FinanceAccount.Status.ACTIVE:
                raise ValidationException("Archived accounts cannot receive new transactions.")
        elif owner_user is not None:
            raise ValidationException("Personal transactions must be linked to a personal finance account.")

        lookup = {**owner, "idempotency_key": idempotency_key}
        if idempotency_key:
            existing = FinanceTransaction.objects.active().filter(**lookup).first()
            if existing is not None:
                replay = FinanceTransactionService._get_idempotent_replay(
                    existing=existing, direction=direction, amount_minor=amount_minor,
                    category=category, occurred_at=occurred_at, currency=currency,
                    description=description, reference=reference, metadata=metadata, account=account,
                )
                FinanceTransactionService._ensure_ledger_journal(replay)
                return replay
        record = FinanceTransaction(
            **owner, account=account, direction=direction, amount_minor=amount_minor,
            currency=currency, category=category, description=description,
            occurred_at=occurred_at, reference=reference, idempotency_key=idempotency_key,
            metadata={} if metadata is None else metadata,
        )
        try:
            with transaction.atomic():
                record.save()
        except IntegrityError as exc:
            if idempotency_key:
                existing = FinanceTransaction.objects.active().filter(**lookup).first()
                if existing is not None:
                    replay = FinanceTransactionService._get_idempotent_replay(
                        existing=existing, direction=direction, amount_minor=amount_minor,
                        category=category, occurred_at=occurred_at, currency=currency,
                        description=description, reference=reference, metadata=metadata, account=account,
                    )
                    FinanceTransactionService._ensure_ledger_journal(replay)
                    return replay
            raise ConflictException("A transaction with this idempotency key already exists.") from exc
        except ValidationError as exc:
            raise ValidationException("Transaction data is invalid.", details=exc.message_dict) from exc
        FinanceTransactionService._ensure_ledger_journal(record)
        return record

    @staticmethod
    @transaction.atomic
    def update_transaction(*, transaction_record: FinanceTransaction, **changes) -> FinanceTransaction:
        if transaction_record.status == FinanceTransaction.Status.VOID:
            raise ValidationException("Void transactions cannot be edited.")
        if transaction_record.status == FinanceTransaction.Status.POSTED:
            raise ValidationException("Posted transactions are immutable. Create a reversal or adjustment instead.")
        allowed = {"direction", "amount_minor", "currency", "category", "description", "occurred_at", "reference", "metadata"}
        for field, value in changes.items():
            if field in allowed:
                setattr(transaction_record, field, value)
        try:
            transaction_record.save()
        except ValidationError as exc:
            raise ValidationException("Transaction data is invalid.", details=exc.message_dict) from exc
        return transaction_record

    @staticmethod
    @transaction.atomic
    def void_transaction(*, transaction_record: FinanceTransaction) -> FinanceTransaction:
        if transaction_record.status == FinanceTransaction.Status.VOID:
            return transaction_record
        if transaction_record.status == FinanceTransaction.Status.POSTED:
            raise ValidationException("Posted transactions cannot be voided. Create a reversal or adjustment instead.")
        transaction_record.status = FinanceTransaction.Status.VOID
        try:
            transaction_record.save()
        except ValidationError as exc:
            raise ValidationException("Transaction data is invalid.", details=exc.message_dict) from exc
        return transaction_record
