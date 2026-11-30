from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel
from apps.finance.services.currency_service import normalize_currency


class FinanceTransaction(AuditableBaseModel):
    class Direction(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    class Status(models.TextChoices):
        POSTED = "posted", "Posted"
        VOID = "void", "Void"

    # organization-only rows remain supported for legacy transactions.
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="finance_transactions",
    )
    owner_user = models.ForeignKey(
        "identity.NexoraUser",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="personal_finance_transactions",
    )
    account = models.ForeignKey(
        "finance.FinanceAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    direction = models.CharField(max_length=8, choices=Direction.choices, db_index=True)
    amount_minor = models.BigIntegerField(validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=3, default="IDR")
    category = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True)
    occurred_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.POSTED, db_index=True)
    reference = models.CharField(max_length=150, blank=True)
    idempotency_key = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    reversal_of = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT,
        related_name="reversal",
    )

    class Meta:
        db_table = "finance_transactions"
        ordering = ("-occurred_at", "-created_at")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(account__isnull=True, owner_user__isnull=True, organization__isnull=False)
                    | Q(account__isnull=False, owner_user__isnull=False, organization__isnull=True)
                    | Q(account__isnull=False, owner_user__isnull=True, organization__isnull=False)
                ),
                name="finance_tx_valid_ownership",
            ),
            models.UniqueConstraint(
                fields=("organization", "idempotency_key"),
                condition=Q(deleted_at__isnull=True) & ~Q(idempotency_key="") & Q(organization__isnull=False),
                name="finance_tx_org_idempotency_unique",
            ),
            models.UniqueConstraint(
                fields=("owner_user", "idempotency_key"),
                condition=Q(deleted_at__isnull=True) & ~Q(idempotency_key="") & Q(owner_user__isnull=False),
                name="finance_tx_user_idempotency_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "occurred_at"), name="finance_tx_org_occurred_idx"),
            models.Index(fields=("organization", "direction", "status"), name="finance_tx_org_flow_idx"),
            models.Index(fields=("owner_user", "occurred_at"), name="finance_tx_user_occurred_idx"),
            models.Index(fields=("account", "occurred_at"), name="finance_tx_account_date_idx"),
        ]

    def clean(self):
        super().clean()
        if self.amount_minor <= 0:
            raise ValidationError({"amount_minor": "Transaction amount must be greater than zero."})
        try:
            self.currency = normalize_currency(self.currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if not isinstance(self.metadata, dict):
            raise ValidationError({"metadata": "Metadata must be a JSON object."})
        if self.account_id:
            account = self.account
            if self.currency != account.currency:
                raise ValidationError({"currency": "Transaction currency must match its finance account currency. Use a dedicated FX workflow for conversion."})
            if account.ownership_type == "personal":
                if self.owner_user_id != account.owner_user_id or self.organization_id is not None:
                    raise ValidationError("Personal transactions must use their account owner's identity only.")
            elif account.ownership_type == "business":
                if self.organization_id != account.organization_id or self.owner_user_id is not None:
                    raise ValidationError("Business transactions must use their account's organization only.")
        elif self.organization_id is None or self.owner_user_id is not None:
            raise ValidationError("Transactions without an account must remain organization-owned legacy records.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Finance transactions must be soft-deleted.")

    def __str__(self) -> str:
        owner_id = self.owner_user_id or self.organization_id
        return f"{owner_id}:{self.direction}:{self.amount_minor}:{self.currency}"
