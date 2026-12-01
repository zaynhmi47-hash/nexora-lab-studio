from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.finance.currency import normalize_currency
from apps.finance.models import FinanceExchangeRate


class FinanceExchangeRateService:
    """Record and resolve explicit FX quotes; never fetch or infer market rates."""

    @staticmethod
    def record_rate(*, base_currency, quote_currency, rate, observed_at, source, reference="", actor=None):
        try:
            base_currency = normalize_currency(base_currency)
            quote_currency = normalize_currency(quote_currency)
            normalized_rate = Decimal(str(rate))
        except (ValueError, InvalidOperation) as exc:
            raise ValidationError({"rate": "Provide supported currencies and a valid decimal rate."}) from exc
        if base_currency == quote_currency:
            raise ValidationError("Base and quote currencies must be different.")
        if not normalized_rate.is_finite() or normalized_rate <= 0:
            raise ValidationError({"rate": "Exchange rate must be a finite positive decimal."})
        if observed_at is None or not timezone.is_aware(observed_at):
            raise ValidationError({"observed_at": "The exchange-rate observation time must include a timezone."})
        if not source or not source.strip():
            raise ValidationError({"source": "Exchange-rate source is required."})
        return FinanceExchangeRate.objects.create(
            base_currency=base_currency,
            quote_currency=quote_currency,
            rate=normalized_rate,
            observed_at=observed_at,
            source=source.strip(),
            reference=reference.strip(),
            recorded_by=actor,
        )

    @staticmethod
    def get_rate(*, base_currency, quote_currency, at=None, max_age=None):
        try:
            base_currency = normalize_currency(base_currency)
            quote_currency = normalize_currency(quote_currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if base_currency == quote_currency:
            return {
                "base_currency": base_currency,
                "quote_currency": quote_currency,
                "rate": Decimal("1"),
                "observed_at": at or timezone.now(),
                "source": "identity",
                "snapshot_id": None,
            }
        effective_at = at or timezone.now()
        if not timezone.is_aware(effective_at):
            raise ValidationError({"at": "The lookup time must include a timezone."})
        rates = FinanceExchangeRate.objects.filter(
            base_currency=base_currency,
            quote_currency=quote_currency,
            observed_at__lte=effective_at,
        )
        if max_age is not None:
            if not isinstance(max_age, timedelta) or max_age.total_seconds() <= 0:
                raise ValidationError({"max_age": "max_age must be a positive timedelta."})
            rates = rates.filter(observed_at__gte=effective_at - max_age)
        snapshot = rates.order_by("-observed_at", "-created_at").first()
        if snapshot is None:
            raise ValidationError({
                "exchange_rate": f"No {base_currency}/{quote_currency} rate snapshot is available for the requested time."
            })
        return {
            "base_currency": snapshot.base_currency,
            "quote_currency": snapshot.quote_currency,
            "rate": snapshot.rate,
            "observed_at": snapshot.observed_at,
            "source": snapshot.source,
            "reference": snapshot.reference,
            "snapshot_id": snapshot.pk,
        }
