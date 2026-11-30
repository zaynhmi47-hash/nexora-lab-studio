from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import AuditableBaseModel
from apps.finance.services.currency_service import normalize_currency


class FinanceStatementImport(AuditableBaseModel):
    class Status(models.TextChoices):
        IMPORTED = "imported", "Imported"
        RECONCILING = "reconciling", "Reconciling"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    account = models.ForeignKey(
        "finance.FinanceAccount", on_delete=models.PROTECT, related_name="statement_imports",
    )
    source_name = models.CharField(max_length=120)
    external_account_ref = models.CharField(max_length=120, blank=True)
    statement_start = models.DateField(null=True, blank=True)
    statement_end = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IMPORTED, db_index=True)
    imported_count = models.PositiveIntegerField(default=0)
    idempotency_key = models.CharField(max_length=128, blank=True, default="")
    request_fingerprint = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "finance_statement_imports"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("account", "idempotency_key"),
                condition=~Q(idempotency_key=""),
                name="finance_stmt_account_idempotency_uniq",
            ),
        ]

    def clean(self):
        super().clean()
        if self.statement_start and self.statement_end and self.statement_end < self.statement_start:
            raise ValidationError({"statement_end": "Statement end must be on or after its start."})
        if not self.source_name.strip():
            raise ValidationError({"source_name": "Statement source name is required."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class FinanceStatementLine(AuditableBaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        MATCHED = "matched", "Matched"
        DUPLICATE = "duplicate", "Duplicate"
        IGNORED = "ignored", "Ignored"

    class MatchMethod(models.TextChoices):
        AUTOMATIC = "automatic", "Automatic"
        MANUAL = "manual", "Manual"

    account = models.ForeignKey(
        "finance.FinanceAccount", on_delete=models.PROTECT, related_name="statement_lines",
    )
    statement_import = models.ForeignKey(
        FinanceStatementImport, on_delete=models.PROTECT, related_name="lines",
    )
    external_id = models.CharField(max_length=150, blank=True)
    transaction_date = models.DateTimeField(db_index=True)
    direction = models.CharField(max_length=8, choices=[("income", "Income"), ("expense", "Expense")])
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3, default="IDR")
    description = models.CharField(max_length=500, blank=True)
    reference = models.CharField(max_length=150, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    matched_transaction = models.OneToOneField(
        "finance.FinanceTransaction", null=True, blank=True, on_delete=models.PROTECT,
        related_name="reconciled_statement_line",
    )
    match_method = models.CharField(max_length=12, choices=MatchMethod.choices, blank=True)
    matched_at = models.DateTimeField(null=True, blank=True)
    matched_by = models.ForeignKey(
        "identity.NexoraUser", null=True, blank=True, on_delete=models.PROTECT,
        related_name="finance_statement_matches",
    )
    duplicate_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="duplicates",
    )

    class Meta:
        db_table = "finance_statement_lines"
        ordering = ("transaction_date", "created_at")
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="finance_statement_amount_positive"),
        ]
        indexes = [
            models.Index(fields=("account", "status", "transaction_date"), name="finance_stmt_status_date_idx"),
        ]

    def clean(self):
        super().clean()
        if self.statement_import_id and self.account_id != self.statement_import.account_id:
            raise ValidationError("Statement line and import must belong to the same finance account.")
        if self.amount_minor <= 0:
            raise ValidationError({"amount_minor": "Statement amount must be greater than zero."})
        try:
            self.currency = normalize_currency(self.currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if self.currency != self.account.currency:
            raise ValidationError({"currency": "Statement currency must match the selected finance account currency."})
        if self.status == self.Status.MATCHED and (not self.matched_transaction_id or not self.matched_at):
            raise ValidationError("Matched statement lines require a transaction and match timestamp.")
        if self.status != self.Status.MATCHED and self.matched_transaction_id:
            raise ValidationError("Only matched statement lines may reference an internal transaction.")
        if self.matched_transaction_id:
            record = self.matched_transaction
            if record.account_id != self.account_id:
                raise ValidationError("Matched transaction must belong to the same finance account.")
            if (record.direction, record.amount_minor, record.currency) != (self.direction, self.amount_minor, self.currency):
                raise ValidationError("Matched transaction amount, direction, and currency must match the statement.")
        if self.status == self.Status.DUPLICATE and not self.duplicate_of_id:
            raise ValidationError("Duplicate statement lines must reference their original row.")
        if self.duplicate_of_id and self.duplicate_of.account_id != self.account_id:
            raise ValidationError("Duplicate statement rows must belong to the same finance account.")

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).first()
            if previous and previous.status == self.Status.MATCHED:
                raise ValidationError("Matched statement lines are immutable; use an audited unmatch workflow.")
        self.full_clean()
        return super().save(*args, **kwargs)


class FinanceReconciliationEvent(AuditableBaseModel):
    class EventType(models.TextChoices):
        IMPORTED = "imported", "Imported"
        AUTO_MATCHED = "auto_matched", "Automatically matched"
        MANUALLY_MATCHED = "manually_matched", "Manually matched"
        DUPLICATE_DETECTED = "duplicate_detected", "Duplicate detected"
        IGNORED = "ignored", "Ignored"
        BATCH_CANCELLED = "batch_cancelled", "Import batch cancelled"

    statement_line = models.ForeignKey(
        FinanceStatementLine, on_delete=models.PROTECT, related_name="events",
    )
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    transaction = models.ForeignKey(
        "finance.FinanceTransaction", null=True, blank=True, on_delete=models.PROTECT,
        related_name="reconciliation_events",
    )
    actor = models.ForeignKey(
        "identity.NexoraUser", null=True, blank=True, on_delete=models.PROTECT,
        related_name="finance_reconciliation_events",
    )
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "finance_reconciliation_events"
        ordering = ("created_at",)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Reconciliation audit events are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Reconciliation audit events cannot be deleted.")
