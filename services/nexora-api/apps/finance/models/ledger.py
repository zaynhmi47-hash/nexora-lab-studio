from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel


class FinanceLedgerAccount(AuditableBaseModel):
    class AccountType(models.TextChoices):
        ASSET = "asset", "Asset"
        LIABILITY = "liability", "Liability"
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"
        CLEARING = "clearing", "Clearing"

    finance_account = models.ForeignKey(
        "finance.FinanceAccount",
        on_delete=models.PROTECT,
        related_name="ledger_accounts",
    )
    account_type = models.CharField(max_length=12, choices=AccountType.choices)
    name = models.CharField(max_length=100)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "finance_ledger_accounts"
        ordering = ("account_type", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("finance_account", "account_type", "name"),
                condition=Q(deleted_at__isnull=True),
                name="finance_ledger_account_name_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("finance_account", "account_type"), name="finance_ledger_type_idx"),
        ]

    def clean(self):
        super().clean()
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError({"name": "Ledger account name is required."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.finance_account_id}:{self.account_type}:{self.name}"


class FinanceJournalEntry(AuditableBaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"

    transaction = models.OneToOneField(
        "finance.FinanceTransaction",
        on_delete=models.PROTECT,
        related_name="journal_entry",
    )
    finance_account = models.ForeignKey(
        "finance.FinanceAccount",
        on_delete=models.PROTECT,
        related_name="journal_entries",
    )
    entry_date = models.DateField()
    description = models.CharField(max_length=500, blank=True)
    debit_total_minor = models.BigIntegerField()
    credit_total_minor = models.BigIntegerField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT, db_index=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "finance_journal_entries"
        ordering = ("-entry_date", "-created_at")
        constraints = [
            models.CheckConstraint(
                condition=Q(debit_total_minor__gt=0) & Q(debit_total_minor=models.F("credit_total_minor")),
                name="finance_journal_totals_balanced",
            ),
        ]
        indexes = [
            models.Index(fields=("finance_account", "entry_date"), name="finance_journal_acct_date_idx"),
        ]

    def clean(self):
        super().clean()
        if self.transaction_id and self.finance_account_id:
            transaction_record = self.transaction
            if transaction_record.account_id != self.finance_account_id:
                raise ValidationError({"finance_account": "Journal account must match the source transaction account."})
            if transaction_record.status != transaction_record.Status.POSTED:
                raise ValidationError({"transaction": "Only posted transactions can be journaled."})
        if self.status == self.Status.POSTED:
            if self.posted_at is None:
                raise ValidationError({"posted_at": "A posted journal entry requires a posting timestamp."})
            if self.pk:
                totals = self.lines.aggregate(
                    debit=models.Sum("debit_minor"),
                    credit=models.Sum("credit_minor"),
                )
                if (totals["debit"] or 0) != self.debit_total_minor or (totals["credit"] or 0) != self.credit_total_minor:
                    raise ValidationError("Journal line totals must match the balanced entry totals.")
                if self.lines.count() < 2:
                    raise ValidationError("A posted journal entry requires at least two lines.")

    def save(self, *args, **kwargs):
        if self.pk and FinanceJournalEntry.objects.filter(pk=self.pk, status=self.Status.POSTED).exists():
            raise ValidationError("Posted journal entries are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Journal entries are immutable and cannot be deleted.")


class FinanceJournalLine(AuditableBaseModel):
    entry = models.ForeignKey(
        FinanceJournalEntry,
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
                name="finance_journal_line_one_side_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.entry_id and self.ledger_account_id:
            if self.entry.finance_account_id != self.ledger_account.finance_account_id:
                raise ValidationError("Journal lines must use ledger accounts from the same finance account.")

    def save(self, *args, **kwargs):
        if self.entry_id and self.entry.status == FinanceJournalEntry.Status.POSTED:
            raise ValidationError("Lines belonging to a posted journal entry are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.entry.status == FinanceJournalEntry.Status.POSTED:
            raise ValidationError("Lines belonging to a posted journal entry cannot be deleted.")
        return super().delete(*args, **kwargs)
