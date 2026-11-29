from __future__ import annotations

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services.transaction_service import FinanceTransactionService


class FinanceTransferService:
    """Create both sides of an internal transfer as one atomic operation."""

    @staticmethod
    @transaction.atomic
    def create_transfer(*, source_account_id, destination_account_id, actor, amount_minor: int,
                        occurred_at, idempotency_key: str, description: str = ""):
        if not idempotency_key or len(idempotency_key) > 70:
            raise ValidationError({"idempotency_key": "Provide a key between 1 and 70 characters."})
        if amount_minor <= 0:
            raise ValidationError({"amount_minor": "Transfer amount must be greater than zero."})
        if source_account_id == destination_account_id:
            raise ValidationError({"destination_account_id": "Source and destination must be different accounts."})

        accounts = {
            account.pk: account
            for account in FinanceAccount.objects.select_for_update().active().filter(
                pk__in=[source_account_id, destination_account_id],
                status=FinanceAccount.Status.ACTIVE,
            )
        }
        source = accounts.get(source_account_id)
        destination = accounts.get(destination_account_id)
        if source is None or destination is None:
            raise ValidationError("Both active accounts must exist and be accessible.")

        if source.ownership_type != destination.ownership_type:
            raise ValidationError("Transfers cannot cross personal and business ownership boundaries.")
        if source.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
            if source.owner_user_id != actor.pk or destination.owner_user_id != actor.pk:
                raise ValidationError("Both personal accounts must belong to the signed-in user.")
            owner = {"owner_user": actor}
        else:
            if source.organization_id != destination.organization_id:
                raise ValidationError("Business transfers must remain within one organization.")
            owner = {"organization": source.organization}

        if source.currency != destination.currency:
            raise ValidationError("Transfers between different currencies are not supported.")
        if source.currency != "IDR":
            raise ValidationError("Only IDR transfers are currently supported.")

        transfer_reference = f"internal-transfer:{idempotency_key}"
        common_metadata = {
            "transfer_reference": transfer_reference,
            "transfer_type": "internal",
        }
        source_metadata = {**common_metadata, "counterparty_account_id": str(destination.pk), "leg": "outgoing"}
        destination_metadata = {**common_metadata, "counterparty_account_id": str(source.pk), "leg": "incoming"}

        outgoing = FinanceTransactionService.create_transaction(
            **owner, account=source, direction=FinanceTransaction.Direction.EXPENSE,
            amount_minor=amount_minor, category="Transfer", currency=source.currency,
            description=description or f"Transfer to {destination.name}",
            occurred_at=occurred_at, reference=transfer_reference,
            idempotency_key=f"transfer:{idempotency_key}:out", metadata=source_metadata,
        )
        incoming = FinanceTransactionService.create_transaction(
            **owner, account=destination, direction=FinanceTransaction.Direction.INCOME,
            amount_minor=amount_minor, category="Transfer", currency=destination.currency,
            description=description or f"Transfer from {source.name}",
            occurred_at=occurred_at, reference=transfer_reference,
            idempotency_key=f"transfer:{idempotency_key}:in", metadata=destination_metadata,
        )
        return {"reference": transfer_reference, "outgoing": outgoing, "incoming": incoming}
