import uuid
import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("finance", "0001_initial"), ("identity", "0001_initial"), ("organizations", "0001_initial")]
    operations = [
        migrations.CreateModel(name="FinanceAccount", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
            ("ownership_type", models.CharField(choices=[("personal", "Personal"), ("business", "Business")], db_index=True, max_length=10)),
            ("name", models.CharField(max_length=100)),
            ("account_type", models.CharField(choices=[("cash", "Cash"), ("bank", "Bank"), ("savings", "Savings"), ("e_wallet", "E-wallet"), ("credit_card", "Credit card"), ("other", "Other")], default="cash", max_length=16)),
            ("currency", models.CharField(default="IDR", max_length=3)),
            ("status", models.CharField(choices=[("active", "Active"), ("archived", "Archived")], db_index=True, default="active", max_length=8)),
            ("metadata", models.JSONField(blank=True, default=dict)),
            ("organization", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="finance_accounts", to="organizations.organization")),
            ("owner_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="personal_finance_accounts", to="identity.nexorauser")),
        ], options={"db_table": "finance_accounts", "ordering": ("name", "created_at")}),
        migrations.AddConstraint(model_name="financeaccount", constraint=models.CheckConstraint(condition=(models.Q(("ownership_type", "personal"), ("owner_user__isnull", False), ("organization__isnull", True)) | models.Q(("ownership_type", "business"), ("owner_user__isnull", True), ("organization__isnull", False))), name="finance_account_valid_owner")),
        migrations.AddConstraint(model_name="financeaccount", constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("ownership_type", "personal")), fields=("owner_user", "name"), name="finance_personal_account_name_unique")),
        migrations.AddConstraint(model_name="financeaccount", constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True), ("ownership_type", "business")), fields=("organization", "name"), name="finance_business_account_name_unique")),
        migrations.AddIndex(model_name="financeaccount", index=models.Index(fields=["owner_user", "status"], name="finance_acct_user_status_idx")),
        migrations.AddIndex(model_name="financeaccount", index=models.Index(fields=["organization", "status"], name="finance_acct_org_status_idx")),
    ]
