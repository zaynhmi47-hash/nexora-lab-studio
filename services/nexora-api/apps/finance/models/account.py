from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from apps.core.models import AuditableBaseModel
from apps.finance.services.currency_service import normalize_currency

class FinanceAccount(AuditableBaseModel):
    class OwnershipType(models.TextChoices):
        PERSONAL = "personal", "Personal"
        BUSINESS = "business", "Business"
    class AccountType(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank"
        SAVINGS = "savings", "Savings"
        E_WALLET = "e_wallet", "E-wallet"
        CREDIT_CARD = "credit_card", "Credit card"
        OTHER = "other", "Other"
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    ownership_type = models.CharField(max_length=10, choices=OwnershipType.choices, db_index=True)
    owner_user = models.ForeignKey("identity.NexoraUser", null=True, blank=True, on_delete=models.PROTECT, related_name="personal_finance_accounts")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT, related_name="finance_accounts")
    name = models.CharField(max_length=100)
    account_type = models.CharField(max_length=16, choices=AccountType.choices, default=AccountType.CASH)
    currency = models.CharField(max_length=3, default="IDR")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "finance_accounts"
        ordering = ("name", "created_at")
        constraints = [
            models.CheckConstraint(condition=(Q(ownership_type="personal", owner_user__isnull=False, organization__isnull=True) | Q(ownership_type="business", owner_user__isnull=True, organization__isnull=False)), name="finance_account_valid_owner"),
            models.UniqueConstraint(fields=("owner_user", "name"), condition=Q(deleted_at__isnull=True, ownership_type="personal"), name="finance_personal_account_name_unique"),
            models.UniqueConstraint(fields=("organization", "name"), condition=Q(deleted_at__isnull=True, ownership_type="business"), name="finance_business_account_name_unique"),
        ]
        indexes = [
            models.Index(fields=("owner_user", "status"), name="finance_acct_user_status_idx"),
            models.Index(fields=("organization", "status"), name="finance_acct_org_status_idx"),
        ]

    def clean(self):
        super().clean()
        if self.ownership_type == self.OwnershipType.PERSONAL:
            if self.owner_user_id is None or self.organization_id is not None:
                raise ValidationError("Personal accounts must belong to one Nexora user only.")
        elif self.ownership_type == self.OwnershipType.BUSINESS:
            if self.organization_id is None or self.owner_user_id is not None:
                raise ValidationError("Business accounts must belong to one organization only.")
        else:
            raise ValidationError({"ownership_type": "Unsupported account ownership type."})
        try:
            self.currency = normalize_currency(self.currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if not isinstance(self.metadata, dict):
            raise ValidationError({"metadata": "Metadata must be a JSON object."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ownership_type}:{self.name}"
