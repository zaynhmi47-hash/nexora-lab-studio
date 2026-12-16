import django.core.validators
import django.db.models.deletion
import django.utils.timezone
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("identity", "0005_session_revoked_event"),
        ("products", "0001_initial"),
        ("capabilities", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Plan",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("key", models.CharField(max_length=64, unique=True, validators=[django.core.validators.RegexValidator(message="Plan keys must be lowercase kebab-case identifiers.", regex="^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")])),
                ("name", models.CharField(max_length=120)),
                ("description", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("active", "Active"), ("inactive", "Inactive"), ("deprecated", "Deprecated")], db_index=True, default="inactive", max_length=16)),
                ("billing_interval", models.CharField(choices=[("free", "Free"), ("monthly", "Monthly"), ("yearly", "Yearly")], max_length=16)),
                ("price_minor", models.PositiveBigIntegerField(default=0)),
                ("currency", models.CharField(default="IDR", max_length=3)),
                ("metadata", models.JSONField(blank=True, default=dict)),
            ],
            options={"db_table": "subscription_plans", "ordering": ("price_minor", "name"), "indexes": [models.Index(fields=["status", "billing_interval"], name="sub_plan_status_interval_idx")], "constraints": [models.CheckConstraint(condition=models.Q(("currency__regex", "^[A-Z]{3}$")), name="subscription_plan_currency_iso"), models.CheckConstraint(condition=models.Q(("billing_interval", "free"), ("price_minor", 0)) | ~models.Q(("billing_interval", "free")), name="subscription_free_plan_zero_price")]},
        ),
        migrations.CreateModel(
            name="PlanCapability",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("enabled", models.BooleanField(default=True)),
                ("limits", models.JSONField(blank=True, default=dict)),
                ("plan", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plan_capabilities", to="subscriptions.plan")),
                ("product_capability", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plan_entitlements", to="capabilities.productcapability")),
            ],
            options={"db_table": "subscription_plan_capabilities", "indexes": [models.Index(fields=["plan", "enabled"], name="sub_plan_cap_enabled_idx")], "constraints": [models.UniqueConstraint(fields=("plan", "product_capability"), name="subscription_plan_capability_unique")]},
        ),
        migrations.CreateModel(
            name="AccountSubscription",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("trialing", "Trialing"), ("active", "Active"), ("past_due", "Past due"), ("canceled", "Canceled"), ("expired", "Expired")], db_index=True, default="pending", max_length=16)),
                ("starts_at", models.DateTimeField()),
                ("current_period_start", models.DateTimeField()),
                ("current_period_end", models.DateTimeField(blank=True, null=True)),
                ("cancel_at_period_end", models.BooleanField(default=False)),
                ("canceled_at", models.DateTimeField(blank=True, null=True)),
                ("source", models.CharField(blank=True, max_length=32)),
                ("external_subscription_id", models.CharField(blank=True, max_length=255)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("plan", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="subscriptions", to="subscriptions.plan")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="subscriptions", to="identity.nexorauser")),
            ],
            options={"db_table": "account_subscriptions", "indexes": [models.Index(fields=["user", "status"], name="account_sub_user_status_idx"), models.Index(fields=["current_period_end", "status"], name="account_sub_period_status_idx")], "constraints": [models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("status__in", ("trialing", "active", "past_due"))), fields=("user",), name="account_one_current_subscription"), models.UniqueConstraint(condition=models.Q(("external_subscription_id", ""), _negated=True), fields=("source", "external_subscription_id"), name="account_external_subscription_unique")]},
        ),
        migrations.CreateModel(
            name="AccountProductLink",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("status", models.CharField(choices=[("linked", "Linked"), ("unlinked", "Unlinked")], db_index=True, default="linked", max_length=16)),
                ("linked_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("unlinked_at", models.DateTimeField(blank=True, null=True)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="account_links", to="products.product")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="application_links", to="identity.nexorauser")),
            ],
            options={"db_table": "account_product_links", "indexes": [models.Index(fields=["user", "status"], name="account_link_user_status_idx")], "constraints": [models.UniqueConstraint(fields=("user", "product"), name="account_product_link_unique")]},
        ),
    ]
