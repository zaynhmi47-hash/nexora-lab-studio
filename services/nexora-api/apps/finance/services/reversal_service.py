from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.exceptions import ConflictException, ValidationException
from apps.finance.models import FinanceTransaction


class FinanceReversalService:
    @staticmethod
    def _post_journals(*records):
        from apps.finance.services.ledger_service import FinanceLedgerService

        for record in records:
            FinanceLedgerService.post_transaction(transaction_record=record)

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
        FinanceReversalService._post_journals(reversal)
        return reversal


    @staticmethod
    @transaction.atomic
    def reverse_transfer(*, transaction_id, actor, idempotency_key: str, description: str = ""):
        """Reverse both legs of an internal transfer in one atomic operation."""
        if not idempotency_key or len(idempotency_key) > 60:
            raise ValidationException("Provide an idempotency key between 1 and 60 characters.")

        original = (
            FinanceTransaction.objects.active()
            .select_for_update()
            .select_related("account", "organization", "owner_user")
            .filter(pk=transaction_id)
            .first()
        )
        if original is None:
            raise ValidationException("The original transfer transaction does not exist.")
        if original.metadata.get("transfer_type") != "internal":
            raise ValidationException("The selected transaction is not an internal transfer.")

        transfer_reference = original.metadata.get("transfer_reference")
        if not transfer_reference:
            raise ValidationException("The transfer pair is missing its reference.")
        owner_filter = (
            {"owner_user": original.owner_user}
            if original.owner_user_id
            else {"organization": original.organization}
        )
        pair = list(
            FinanceTransaction.objects.active()
            .select_for_update()
            .select_related("account")
            .filter(**owner_filter, metadata__transfer_reference=transfer_reference)
            .order_by("metadata__leg", "pk")
        )
        if len(pair) != 2 or {item.metadata.get("leg") for item in pair} != {"outgoing", "incoming"}:
            raise ValidationException("The original transfer does not contain exactly two valid legs.")
        outgoing = next(item for item in pair if item.metadata["leg"] == "outgoing")
        incoming = next(item for item in pair if item.metadata["leg"] == "incoming")
        if any(item.status != FinanceTransaction.Status.POSTED for item in pair):
            raise ValidationException("Only fully posted transfers can be reversed.")
        if outgoing.amount_minor != incoming.amount_minor or outgoing.currency != incoming.currency:
            raise ValidationException("The transfer legs are not balanced and cannot be reversed automatically.")
        if original.owner_user_id:
            if outgoing.owner_user_id != actor.pk or incoming.owner_user_id != actor.pk:
                raise ValidationException("Both transfer legs must belong to the signed-in user.")
        elif outgoing.organization_id != incoming.organization_id:
            raise ValidationException("Both transfer legs must belong to the same organization.")

        key_out = f"paired-reversal:{idempotency_key}:out"
        key_in = f"paired-reversal:{idempotency_key}:in"
        existing = list(FinanceTransaction.objects.active().filter(
            **owner_filter, idempotency_key__in=[key_out, key_in]
        ))
        if existing:
            by_key = {item.idempotency_key: item for item in existing}
            if (
                len(existing) == 2
                and key_out in by_key and key_in in by_key
                and by_key[key_out].reversal_of_id == outgoing.pk
                and by_key[key_in].reversal_of_id == incoming.pk
            ):
                return {
                    "reference": by_key[key_out].metadata["transfer_reference"],
                    "outgoing": by_key[key_in],
                    "incoming": by_key[key_out],
                }
            raise ConflictException("This idempotency key is already used by another transaction.")
        if (
            outgoing.reversal_of_id or incoming.reversal_of_id
            or hasattr(outgoing, "reversal") or hasattr(incoming, "reversal")
        ):
            raise ConflictException("This transfer has already been reversed.")

        reversal_reference = f"internal-transfer-reversal:{idempotency_key}"
        now = timezone.now()
        def make_reversal(source, *, key, direction, leg, counterparty):
            return FinanceTransaction(
                organization=source.organization,
                owner_user=source.owner_user,
                account=source.account,
                direction=direction,
                amount_minor=source.amount_minor,
                currency=source.currency,
                category="Transfer reversal",
                description=(description[:500] if description else f"Reversal of transfer {transfer_reference}"),
                occurred_at=now,
                status=FinanceTransaction.Status.POSTED,
                reference=reversal_reference,
                idempotency_key=key,
                metadata={
                    "transfer_type": "internal",
                    "transfer_action": "reversal",
                    "transfer_reference": reversal_reference,
                    "reversal_of_transfer_reference": transfer_reference,
                    "reversal_of": str(source.pk),
                    "leg": leg,
                    "counterparty_account_id": str(counterparty.account_id),
                },
                reversal_of=source,
            )

        reversed_outgoing = make_reversal(
            outgoing, key=key_out, direction=FinanceTransaction.Direction.INCOME,
            leg="incoming", counterparty=incoming,
        )
        reversed_incoming = make_reversal(
            incoming, key=key_in, direction=FinanceTransaction.Direction.EXPENSE,
            leg="outgoing", counterparty=outgoing,
        )
        try:
            reversed_outgoing.save()
            reversed_incoming.save()
        except IntegrityError as exc:
            raise ConflictException("This transfer has already been reversed or the key was reused.") from exc
        FinanceReversalService._post_journals(reversed_outgoing, reversed_incoming)
        return {
            "reference": reversal_reference,
            "outgoing": reversed_incoming,
            "incoming": reversed_outgoing,
        }
