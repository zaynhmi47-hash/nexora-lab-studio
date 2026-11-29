from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.exceptions import ConflictException, ValidationException
from apps.finance.models import FinanceTransaction


class FinanceReversalService:
    """Create a new posted opposite entry; never mutate the source transaction."""

    @staticmethod
    @transaction.atomic
    def reverse_transaction(*, transaction_id, idempotency_key: str, description: str = ""):
        if not idempotency_key or len(idempotency_key) > 100:
            raise ValidationException("Provide an idempotency key between 1 and 100 characters.")

        original = (
            FinanceTransaction.objects.active()
            .select_for_update()
            .select_related("account", "organization", "owner_user")
            .filter(pk=transaction_id)
            .first()
        )
        if original is None:
            raise ValidationException("The original transaction does not exist.")

        owner_filter = (
            {"owner_user": original.owner_user}
            if original.owner_user_id
            else {"organization": original.organization}
        )
        existing_key = FinanceTransaction.objects.active().filter(
            **owner_filter, idempotency_key=idempotency_key
        ).first()
        if existing_key is not None:
            if existing_key.reversal_of_id == original.pk:
                return existing_key
            raise ConflictException("This idempotency key is already used by another transaction.")

        existing_reversal = getattr(original, "reversal", None)
        if existing_reversal is not None:
            raise ConflictException("This transaction has already been reversed.")

        if original.status != FinanceTransaction.Status.POSTED:
            raise ValidationException("Only posted transactions can be reversed.")
        if original.metadata.get("transfer_type") == "internal":
            raise ValidationException(
                "Internal transfer entries must be reversed as a paired transfer; individual reversal is blocked."
            )
        if original.reversal_of_id is not None:
            raise ValidationException("A reversal entry cannot itself be reversed.")

        reversal = FinanceTransaction(
            organization=original.organization,
            owner_user=original.owner_user,
            account=original.account,
            direction=(
                FinanceTransaction.Direction.EXPENSE
                if original.direction == FinanceTransaction.Direction.INCOME
                else FinanceTransaction.Direction.INCOME
            ),
            amount_minor=original.amount_minor,
            currency=original.currency,
            category=original.category,
            description=description[:500] if description else f"Reversal of transaction {original.pk}",
            occurred_at=timezone.now(),
            status=FinanceTransaction.Status.POSTED,
            reference=f"reversal:{original.pk}",
            idempotency_key=idempotency_key,
            metadata={
                "reversal_type": "full",
                "reversal_of": str(original.pk),
                "original_reference": original.reference,
            },
            reversal_of=original,
        )
        try:
            reversal.save()
        except IntegrityError as exc:
            raise ConflictException("This transaction has already been reversed or the key was reused.") from exc
        return reversal
