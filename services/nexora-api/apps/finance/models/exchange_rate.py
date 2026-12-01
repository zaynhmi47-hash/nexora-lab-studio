from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel
from apps.finance.currency import normalize_currency


class FinanceExchangeRate(AuditableBaseModel):
    """Immutable, timestamped FX quote. Rate means 1 base unit = rate quote units."""

    account = models.ForeignKey(
        "finance.FinanceAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="exchange_rate_snapshots",
    )
    base_currency = models.CharField(max_length=3)
    quote_currency = models.CharField(max_length=3)
    rate = models.DecimalField(max_digits=24, decimal_places=12)
    observed_at = models.DateTimeField(db_index=True)
    source = models.CharField(max_length=120)
    reference = models.CharField(max_length=180, blank=True)
    recorded_by = models.ForeignKey(
        "identity.NexoraUser",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="recorded_finance_exchange_rates",
    )

    class Meta:
        db_table = "finance_exchange_rates"
        ordering = ("-observed_at", "-created_at")
        constraints = [
            models.CheckConstraint(
                condition=~Q(base_currency=models.F("quote_currency")),
                name="finance_fx_distinct_currencies",
            ),
            models.CheckConstraint(
                condition=Q(rate__gt=0),
                name="finance_fx_rate_positive",
            ),
        ]
        indexes = [
            models.Index(
                fields=("base_currency", "quote_currency", "observed_at"),
                name="finance_fx_pair_time_idx",
            ),
            models.Index(
                fields=("account", "base_currency", "quote_currency", "observed_at"),
                name="finance_fx_acct_pair_idx",
            ),
        ]

    def clean(self):
        super().clean()
        try:
            self.base_currency = normalize_currency(self.base_currency)
            self.quote_currency = normalize_currency(self.quote_currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if self.base_currency == self.quote_currency:
            raise ValidationError("Base and quote currencies must be different.")
        if not self.rate.is_finite() or self.rate <= Decimal("0"):
            raise ValidationError({"rate": "Exchange rate must be a finite positive decimal."})
        if not self.source.strip():
            raise ValidationError({"source": "Exchange-rate source is required."})

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Exchange-rate snapshots are immutable; record a new quote instead.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Exchange-rate snapshots cannot be deleted.")

    def __str__(self):
        return f"1 {self.base_currency} = {self.rate} {self.quote_currency}"
