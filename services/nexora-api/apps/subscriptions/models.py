from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import AuditableBaseModel


class Plan(AuditableBaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        DEPRECATED = "deprecated", "Deprecated"

    class BillingInterval(models.TextChoices):
        FREE = "free", "Free"
        MONTHLY = "monthly", "Monthly"
        YEARLY = "yearly", "Yearly"

    key = models.CharField(
        max_length=64,
        unique=True,
        validators=[RegexValidator(
            regex=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$",
            message="Plan keys must be lowercase kebab-case identifiers.",
        )],
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.INACTIVE, db_index=True)
    billing_interval = models.CharField(max_length=16, choices=BillingInterval.choices)
    price_minor = models.PositiveBigIntegerField(default=0)
    currency = models.CharField(max_length=3, default="IDR")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "subscription_plans"
        ordering = ("price_minor", "name")
        constraints = [
            models.CheckConstraint(condition=Q(currency__regex=r"^[A-Z]{3}$"), name="subscription_plan_currency_iso"),
            models.CheckConstraint(
                condition=Q(billing_interval="free", price_minor=0) | ~Q(billing_interval="free"),
                name="subscription_free_plan_zero_price",
            ),
        ]
        indexes = [models.Index(fields=("status", "billing_interval"), name="sub_plan_status_interval_idx")]

    def clean(self):
        super().clean()
        if not isinstance(self.metadata, dict):
            raise ValidationError({"metadata": "Plan metadata must be a JSON object."})
        if self.billing_interval == self.BillingInterval.FREE and self.price_minor != 0:
            raise ValidationError({"price_minor": "Free plans must have a zero price."})
        if self.billing_interval != self.BillingInterval.FREE and self.price_minor <= 0:
            raise ValidationError({"price_minor": "Paid plans must have a positive price."})
        if self.pk:
            old_key = type(self).objects.filter(pk=self.pk).values_list("key", flat=True).first()
            if old_key is not None and old_key != self.key:
                raise ValidationError({"key": "Plan keys are immutable."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Plans must be soft-deleted.")


class PlanCapability(AuditableBaseModel):
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="plan_capabilities")
    product_capability = models.ForeignKey(
        "capabilities.ProductCapability",
        on_delete=models.PROTECT,
        related_name="plan_entitlements",
    )
    enabled = models.BooleanField(default=True)
    limits = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "subscription_plan_capabilities"
        constraints = [
            models.UniqueConstraint(
                fields=("plan", "product_capability"),
                name="subscription_plan_capability_unique",
            ),
        ]
        indexes = [models.Index(fields=("plan", "enabled"), name="sub_plan_cap_enabled_idx")]

    def clean(self):
        super().clean()
        if not isinstance(self.limits, dict):
            raise ValidationError({"limits": "Entitlement limits must be a JSON object."})
        if self.product_capability_id and self.plan_id:
            if self.product_capability.deleted_at is not None:
                raise ValidationError({"product_capability": "Deleted product capabilities cannot be assigned."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Plan entitlements must be soft-deleted.")


class AccountSubscription(AuditableBaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        TRIALING = "trialing", "Trialing"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Past due"
        CANCELED = "canceled", "Canceled"
        EXPIRED = "expired", "Expired"

    user = models.ForeignKey("identity.NexoraUser", on_delete=models.PROTECT, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    starts_at = models.DateTimeField()
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    canceled_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=32, blank=True)
    external_subscription_id = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "account_subscriptions"
        constraints = [
            models.UniqueConstraint(
                fields=("user",),
                condition=Q(
                    status__in=("trialing", "active", "past_due"),
                    deleted_at__isnull=True,
                ),
                name="account_one_current_subscription",
            ),
            models.UniqueConstraint(
                fields=("source", "external_subscription_id"),
                condition=~Q(external_subscription_id=""),
                name="account_external_subscription_unique",
            ),
        ]
        indexes = [
            models.Index(fields=("user", "status"), name="account_sub_user_status_idx"),
            models.Index(fields=("current_period_end", "status"), name="account_sub_period_status_idx"),
        ]

    def clean(self):
        super().clean()
        if not isinstance(self.metadata, dict):
            raise ValidationError({"metadata": "Subscription metadata must be a JSON object."})
        if self.current_period_end and self.current_period_end <= self.current_period_start:
            raise ValidationError({"current_period_end": "The billing period end must be after its start."})
        if self.status in (self.Status.ACTIVE, self.Status.TRIALING) and self.plan.status != Plan.Status.ACTIVE:
            raise ValidationError({"plan": "Only active plans can have an active subscription."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def grants_access(self) -> bool:
        now = timezone.now()
        return (
            self.deleted_at is None
            and self.status in (self.Status.ACTIVE, self.Status.TRIALING)
            and self.starts_at <= now
            and (self.current_period_end is None or self.current_period_end > now)
            and self.plan.status == Plan.Status.ACTIVE
            and self.plan.deleted_at is None
        )


class AccountProductLink(AuditableBaseModel):
    class Status(models.TextChoices):
        LINKED = "linked", "Linked"
        UNLINKED = "unlinked", "Unlinked"

    user = models.ForeignKey("identity.NexoraUser", on_delete=models.CASCADE, related_name="application_links")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="account_links")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.LINKED, db_index=True)
    linked_at = models.DateTimeField(default=timezone.now)
    unlinked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "account_product_links"
        constraints = [
            models.UniqueConstraint(fields=("user", "product"), name="account_product_link_unique"),
        ]
        indexes = [models.Index(fields=("user", "status"), name="account_link_user_status_idx")]

    def clean(self):
        super().clean()
        if self.status == self.Status.LINKED and self.unlinked_at is not None:
            raise ValidationError({"unlinked_at": "A linked application cannot have an unlink timestamp."})
        if self.status == self.Status.UNLINKED and self.unlinked_at is None:
            raise ValidationError({"unlinked_at": "An unlinked application must record when it was unlinked."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Application link history must be retained.")



class BillingEvent(AuditableBaseModel):
    """Minimal, append-only record of a provider event after signature verification."""

    class Status(models.TextChoices):
        VERIFIED = "verified", "Verified"
        PROCESSED = "processed", "Processed"
        REJECTED = "rejected", "Rejected"

    provider = models.CharField(max_length=32)
    event_id = models.CharField(max_length=255)
    event_type = models.CharField(max_length=120)
    payload_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.VERIFIED, db_index=True)
    verified_at = models.DateTimeField()
    processed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "billing_events"
        constraints = [
            models.UniqueConstraint(fields=("provider", "event_id"), name="billing_provider_event_unique"),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="billing_event_status_created_idx"),
        ]

    def clean(self):
        super().clean()
        if self.status == self.Status.PROCESSED and self.processed_at is None:
            raise ValidationError({"processed_at": "Processed billing events require a processed timestamp."})
        if self.status != self.Status.PROCESSED and self.processed_at is not None:
            raise ValidationError({"processed_at": "Only processed billing events may have a processed timestamp."})

    def save(self, *args, **kwargs):
        if self.pk:
            original = type(self).objects.filter(pk=self.pk).values(
                "provider", "event_id", "event_type", "payload_sha256", "verified_at"
            ).first()
            if original and any(
                original[field] != getattr(self, field)
                for field in ("provider", "event_id", "event_type", "payload_sha256", "verified_at")
            ):
                raise ValidationError("Billing event identity and verification evidence are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def soft_delete(self):
        raise ValidationError("Billing event records are append-only.")

    def delete(self, *args, **kwargs):
        raise ValidationError("Billing event records are append-only.")
