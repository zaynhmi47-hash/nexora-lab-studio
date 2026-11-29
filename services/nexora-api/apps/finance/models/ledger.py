from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class FinanceLedgerAccount(AuditableBaseModel):
    class AccountType(models.TextChoices):
        ASSET = "asset", "Asset"
        LIABILITY = "liability", "Liability"
        EQUITY = "equity", "Equity"
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    account = models.ForeignKey(
        "finance.FinanceAccount",
        on_delete=models.PROTECT,
        related_name="ledger_accounts",
    )
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=120)
    account_type = models.CharField(max_length=12, choices=AccountType.choices)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "finance_ledger_accounts"
        ordering = ("code", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("account", "code"),
                condition=Q(deleted_at__isnull=True),
                name="finance_ledger_code_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("account", "account_type", "is_active"), name="finance_ledger_type_idx"),
        ]

    def clean(self):
        super().clean()
        if not self.code.strip():
            raise ValidationError({"code": "Ledger account code is required."})
        if not self.name.strip():
            raise ValidationError({"name": "Ledger account name is required."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.account_id}:{self.code}:{self.name}"


class FinanceJournalEntry(AuditableBaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"

    transaction = models.OneToOneField(
        "finance.FinanceTransaction",
        on_delete=models.PROTECT,
        related_name="journal_entry",
    )
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT, db_index=True)
    description = models.CharField(max_length=500, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "finance_journal_entries"
        ordering = ("-posted_at", "-created_at")
        indexes = [
            models.Index(fields=("status", "posted_at"), name="finance_journal_status_idx"),
        ]

    def clean(self):
        super().clean()
        if self.status == self.Status.POSTED and self.posted_at is None:
            raise ValidationError({"posted_at": "Posted journal entries require a posting timestamp."})
        if self.status == self.Status.DRAFT and self.posted_at is not None:
            raise ValidationError({"posted_at": "Draft journal entries cannot have a posting timestamp."})

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).only("status").first()
            if previous and previous.status == self.Status.POSTED:
                raise ValidationError("Posted journal entries are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Journal entries are immutable; create a reversing transaction instead.")


class FinanceJournalLine(AuditableBaseModel):
    entry = models.ForeignKey(
        "finance.FinanceJournalEntry",
        on_delete=models.PROTECT,
        related_name="lines",
    )
    ledger_account = models.ForeignKey(
        FinanceLedgerAccount,
        on_delete=models.PROTECT,
        related_name="journal_lines",
    )
    line_number = models.PositiveSmallIntegerField()
    debit_minor = models.BigIntegerField(default=0)
    credit_minor = models.BigIntegerField(default=0)
    memo = models.CharField(max_length=250, blank=True)

    class Meta:
        db_table = "finance_journal_lines"
        ordering = ("line_number",)
        constraints = [
            models.UniqueConstraint(fields=("entry", "line_number"), name="finance_journal_line_number_unique"),
            models.CheckConstraint(
                condition=(
                    (Q(debit_minor__gt=0) & Q(credit_minor=0))
                    | (Q(credit_minor__gt=0) & Q(debit_minor=0))
                ),
                name="finance_journal_line_one_side",
            ),
        ]

    def clean(self):
        super().clean()
        if self.entry_id and self.entry.status == FinanceJournalEntry.Status.POSTED:
            raise ValidationError("Lines cannot be changed after the journal is posted.")
        if self.ledger_account_id and self.entry_id:
            if self.ledger_account.account_id != self.entry.transaction.account_id:
                raise ValidationError("Journal lines must use ledger accounts belonging to the transaction account.")

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.select_related("entry").filter(pk=self.pk).first()
            if previous and previous.entry.status == FinanceJournalEntry.Status.POSTED:
                raise ValidationError("Posted journal lines are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.entry.status == FinanceJournalEntry.Status.POSTED:
            raise ValidationError("Posted journal lines are immutable.")
        return super().delete(*args, **kwargs)
