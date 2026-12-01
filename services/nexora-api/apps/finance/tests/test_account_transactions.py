from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core.exceptions import ConflictException, ValidationException
from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services import FinanceTransactionService
from apps.identity.models import NexoraUser
from apps.organizations.models import Organization


class AccountTransactionTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(email="personal-finance@example.test", status=NexoraUser.Status.ACTIVE)
        self.other_user = NexoraUser.objects.create(email="other-finance@example.test", status=NexoraUser.Status.ACTIVE)
        self.organization = Organization.objects.create(name="Account Co", slug="account-co")
        self.personal_account = FinanceAccount.objects.create(
            ownership_type="personal", owner_user=self.user, name="Daily Wallet",
        )
        self.other_personal_account = FinanceAccount.objects.create(
            ownership_type="personal", owner_user=self.other_user, name="Other Wallet",
        )
        self.business_account = FinanceAccount.objects.create(
            ownership_type="business", organization=self.organization, name="Operating Cash",
        )
        self.occurred_at = datetime(2026, 11, 29, 10, tzinfo=timezone.utc)

    def test_personal_transaction_is_linked_to_user_and_account(self):
        record = FinanceTransactionService.create_transaction(
            owner_user=self.user, account=self.personal_account, direction="expense",
            amount_minor=12500, category="Food", occurred_at=self.occurred_at,
        )
        self.assertEqual(record.owner_user_id, self.user.pk)
        self.assertEqual(record.account_id, self.personal_account.pk)
        self.assertIsNone(record.organization_id)

    def test_personal_owner_cannot_post_to_another_users_account(self):
        with self.assertRaises(ValidationException):
            FinanceTransactionService.create_transaction(
                owner_user=self.user, account=self.other_personal_account, direction="expense",
                amount_minor=1000, category="Food", occurred_at=self.occurred_at,
            )

    def test_business_transaction_is_linked_to_organization_account(self):
        record = FinanceTransactionService.create_transaction(
            organization=self.organization, account=self.business_account, direction="income",
            amount_minor=50000, category="Sales", occurred_at=self.occurred_at,
        )
        self.assertEqual(record.organization_id, self.organization.pk)
        self.assertEqual(record.account_id, self.business_account.pk)
        self.assertIsNone(record.owner_user_id)

    def test_archived_account_rejects_new_transactions(self):
        self.personal_account.status = FinanceAccount.Status.ARCHIVED
        self.personal_account.save()
        with self.assertRaises(ValidationException):
            FinanceTransactionService.create_transaction(
                owner_user=self.user, account=self.personal_account, direction="expense",
                amount_minor=1000, category="Food", occurred_at=self.occurred_at,
            )

    def test_personal_idempotency_is_scoped_to_owner(self):
        payload = dict(owner_user=self.user, account=self.personal_account, direction="expense",
                       amount_minor=1000, category="Food", occurred_at=self.occurred_at,
                       idempotency_key="personal-entry-1")
        first = FinanceTransactionService.create_transaction(**payload)
        replay = FinanceTransactionService.create_transaction(**payload)
        self.assertEqual(first.pk, replay.pk)
        with self.assertRaises(ConflictException):
            FinanceTransactionService.create_transaction(**{**payload, "amount_minor": 2000})

    def test_database_rejects_personal_transaction_without_account(self):
        with self.assertRaises(ValidationError):
            FinanceTransaction.objects.create(
                owner_user=self.user, direction="expense", amount_minor=1000,
                category="Food", occurred_at=self.occurred_at,
            )

    def test_account_transaction_must_use_the_accounts_currency(self):
        usd_account = FinanceAccount.objects.create(
            ownership_type="personal", owner_user=self.user, name="USD Wallet", currency="USD",
        )
        with self.assertRaises(ValidationException):
            FinanceTransactionService.create_transaction(
                owner_user=self.user, account=usd_account, direction="expense",
                amount_minor=1250, currency="IDR", category="Food", occurred_at=self.occurred_at,
            )

    def test_account_transaction_accepts_matching_non_idr_currency(self):
        usd_account = FinanceAccount.objects.create(
            ownership_type="personal", owner_user=self.user, name="USD Wallet", currency="USD",
        )
        record = FinanceTransactionService.create_transaction(
            owner_user=self.user, account=usd_account, direction="expense",
            amount_minor=1250, currency="USD", category="Food", occurred_at=self.occurred_at,
        )
        self.assertEqual(record.currency, "USD")
        self.assertEqual(record.amount_minor, 1250)

    def test_account_transaction_defaults_to_the_account_currency(self):
        usd_account = FinanceAccount.objects.create(
            ownership_type="personal", owner_user=self.user, name="USD Wallet", currency="USD",
        )
        record = FinanceTransactionService.create_transaction(
            owner_user=self.user, account=usd_account, direction="income",
            amount_minor=1250, category="Salary", occurred_at=self.occurred_at,
        )
        self.assertEqual(record.currency, "USD")
