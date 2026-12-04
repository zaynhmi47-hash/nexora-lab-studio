from datetime import datetime, timezone

from django.test import TestCase

from apps.core.exceptions import ConflictException
from apps.finance.models import FinanceTransaction
from apps.finance.services import FinanceTransactionService
from apps.organizations.models import Organization


class FinanceTransactionIdempotencyTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Idempotency Co", slug="idempotency-co")
        self.payload = {
            "organization": self.organization,
            "direction": FinanceTransaction.Direction.EXPENSE,
            "amount_minor": 125_000,
            "category": "Supplies",
            "occurred_at": datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            "currency": "IDR",
            "description": "Office supplies",
            "reference": "INV-100",
            "idempotency_key": "mobile-request-001",
            "metadata": {"source": "mobile"},
        }

    def test_same_key_and_same_payload_returns_existing_transaction(self):
        first = FinanceTransactionService.create_transaction(**self.payload)
        replay = FinanceTransactionService.create_transaction(**self.payload)

        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(FinanceTransaction.objects.filter(organization=self.organization).count(), 1)

    def test_same_key_with_different_payload_is_rejected(self):
        FinanceTransactionService.create_transaction(**self.payload)

        with self.assertRaises(ConflictException):
            FinanceTransactionService.create_transaction(**{**self.payload, "amount_minor": 250_000})

        self.assertEqual(FinanceTransaction.objects.filter(organization=self.organization).count(), 1)


class FinanceTransactionImmutabilityTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Immutable Co", slug="immutable-co")
        self.transaction = FinanceTransaction.objects.create(
            organization=self.organization,
            direction=FinanceTransaction.Direction.EXPENSE,
            amount_minor=75_000,
            category="Supplies",
            occurred_at=datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            currency="IDR",
            description="Printer paper",
            status=FinanceTransaction.Status.POSTED,
        )

    def test_posted_transaction_cannot_be_updated_through_service(self):
        from apps.core.exceptions import ValidationException

        with self.assertRaises(ValidationException):
            FinanceTransactionService.update_transaction(
                transaction_record=self.transaction,
                amount_minor=1,
            )

        self.transaction.refresh_from_db()
        self.assertEqual(self.transaction.amount_minor, 75_000)

    def test_void_transaction_remains_immutable(self):
        from apps.core.exceptions import ValidationException

        self.transaction.status = FinanceTransaction.Status.VOID
        self.transaction.save()

        with self.assertRaises(ValidationException):
            FinanceTransactionService.update_transaction(
                transaction_record=self.transaction,
                description="Attempted edit",
            )

    def test_posted_transaction_cannot_be_voided_through_service(self):
        from apps.core.exceptions import ValidationException

        with self.assertRaises(ValidationException):
            FinanceTransactionService.void_transaction(transaction_record=self.transaction)

        self.transaction.refresh_from_db()
        self.assertEqual(self.transaction.status, FinanceTransaction.Status.POSTED)
