from datetime import datetime, timezone

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services.transfer_service import FinanceTransferService
from apps.identity.models import NexoraUser
from apps.organizations.models import Organization


class FinanceTransferServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="transfer-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="transfer-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.organization = Organization.objects.create(name="Transfer Co", slug="transfer-co")
        self.source = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Cash wallet",
        )
        self.destination = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Savings wallet",
        )
        self.foreign_account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.other_user,
            name="Other wallet",
        )
        self.occurred_at = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)

    def transfer(self, **overrides):
        payload = {
            "source_account_id": self.source.pk,
            "destination_account_id": self.destination.pk,
            "actor": self.user,
            "amount_minor": 25000,
            "occurred_at": self.occurred_at,
            "idempotency_key": "transfer-test-001",
            "description": "Move to savings",
        }
        payload.update(overrides)
        return FinanceTransferService.create_transfer(**payload)

    def test_transfer_creates_balanced_pair_atomically(self):
        result = self.transfer()
        self.assertEqual(result["outgoing"].direction, FinanceTransaction.Direction.EXPENSE)
        self.assertEqual(result["incoming"].direction, FinanceTransaction.Direction.INCOME)
        self.assertEqual(result["outgoing"].amount_minor, result["incoming"].amount_minor)
        self.assertEqual(result["outgoing"].account_id, self.source.pk)
        self.assertEqual(result["incoming"].account_id, self.destination.pk)
        self.assertEqual(result["outgoing"].metadata["transfer_reference"], result["incoming"].metadata["transfer_reference"])
        self.assertEqual(FinanceTransaction.objects.filter(reference=result["reference"]).count(), 2)

    def test_same_key_replays_both_legs_without_duplicate_rows(self):
        first = self.transfer()
        replay = self.transfer()
        self.assertEqual(first["outgoing"].pk, replay["outgoing"].pk)
        self.assertEqual(first["incoming"].pk, replay["incoming"].pk)
        self.assertEqual(FinanceTransaction.objects.filter(reference=first["reference"]).count(), 2)

    def test_personal_transfer_cannot_target_another_users_account(self):
        with self.assertRaises(ValidationError):
            self.transfer(destination_account_id=self.foreign_account.pk)

    def test_transfer_rejects_same_account(self):
        with self.assertRaises(ValidationError):
            self.transfer(destination_account_id=self.source.pk)

    def test_transfer_rejects_personal_to_business_boundary(self):
        business = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.BUSINESS,
            organization=self.organization,
            name="Company operating cash",
        )
        with self.assertRaises(ValidationError):
            self.transfer(destination_account_id=business.pk)

    def test_transfer_rejects_non_positive_amount(self):
        with self.assertRaises(ValidationError):
            self.transfer(amount_minor=0)

    def test_transfer_rejects_archived_account(self):
        self.destination.status = FinanceAccount.Status.ARCHIVED
        self.destination.save()
        with self.assertRaises(ValidationError):
            self.transfer()
