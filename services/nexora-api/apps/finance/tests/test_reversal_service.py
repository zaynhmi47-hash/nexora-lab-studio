from datetime import datetime, timezone

from django.test import TestCase

from apps.core.exceptions import ConflictException, ValidationException
from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services.reversal_service import FinanceReversalService
from apps.identity.models import NexoraUser


class FinanceReversalServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="reversal-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Daily account",
        )
        self.original = FinanceTransaction.objects.create(
            owner_user=self.user,
            account=self.account,
            direction=FinanceTransaction.Direction.INCOME,
            amount_minor=125000,
            category="Salary",
            occurred_at=datetime(2026, 11, 29, 9, tzinfo=timezone.utc),
            description="Monthly salary",
        )

    def reverse(self, **overrides):
        payload = {"transaction_id": self.original.pk, "idempotency_key": "reverse-key-001"}
        payload.update(overrides)
        return FinanceReversalService.reverse_transaction(**payload)

    def test_reversal_creates_opposite_posted_entry_and_preserves_original(self):
        original_description = self.original.description
        reversal = self.reverse()
        self.original.refresh_from_db()
        self.assertEqual(self.original.status, FinanceTransaction.Status.POSTED)
        self.assertEqual(self.original.description, original_description)
        self.assertEqual(reversal.reversal_of_id, self.original.pk)
        self.assertEqual(reversal.direction, FinanceTransaction.Direction.EXPENSE)
        self.assertEqual(reversal.amount_minor, self.original.amount_minor)
        self.assertEqual(reversal.status, FinanceTransaction.Status.POSTED)

    def test_same_key_replays_same_reversal(self):
        first = self.reverse()
        replay = self.reverse()
        self.assertEqual(first.pk, replay.pk)
        self.assertEqual(FinanceTransaction.objects.filter(reversal_of=self.original).count(), 1)

    def test_second_key_cannot_reverse_twice(self):
        self.reverse()
        with self.assertRaises(ConflictException):
            self.reverse(idempotency_key="reverse-key-002")

    def test_void_transaction_cannot_be_reversed(self):
        self.original.status = FinanceTransaction.Status.VOID
        self.original.save()
        with self.assertRaises(ValidationException):
            self.reverse()

    def test_internal_transfer_leg_cannot_be_reversed_individually(self):
        self.original.metadata = {"transfer_type": "internal"}
        self.original.save()
        with self.assertRaises(ValidationException):
            self.reverse()

    def test_reversal_cannot_be_reversed_again(self):
        reversal = self.reverse()
        with self.assertRaises(ValidationException):
            FinanceReversalService.reverse_transaction(
                transaction_id=reversal.pk,
                idempotency_key="reverse-of-reversal",
            )


    def test_internal_transfer_is_reversed_as_two_linked_entries(self):
        from apps.finance.services.transfer_service import FinanceTransferService

        destination = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Savings account",
        )
        transfer = FinanceTransferService.create_transfer(
            source_account_id=self.account.pk,
            destination_account_id=destination.pk,
            actor=self.user,
            amount_minor=50000,
            occurred_at=datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            idempotency_key="original-transfer-001",
        )
        result = FinanceReversalService.reverse_transfer(
            transaction_id=transfer["outgoing"].pk,
            actor=self.user,
            idempotency_key="reverse-transfer-001",
        )
        self.assertEqual(result["outgoing"].direction, FinanceTransaction.Direction.EXPENSE)
        self.assertEqual(result["incoming"].direction, FinanceTransaction.Direction.INCOME)
        self.assertEqual(result["outgoing"].amount_minor, result["incoming"].amount_minor)
        self.assertEqual(result["outgoing"].reversal_of_id, transfer["incoming"].pk)
        self.assertEqual(result["incoming"].reversal_of_id, transfer["outgoing"].pk)
        self.assertEqual(
            FinanceTransaction.objects.filter(
                metadata__transfer_reference=transfer["reference"]
            ).count(),
            2,
        )

    def test_paired_transfer_reversal_replays_same_pair(self):
        from apps.finance.services.transfer_service import FinanceTransferService

        destination = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Replay savings",
        )
        transfer = FinanceTransferService.create_transfer(
            source_account_id=self.account.pk,
            destination_account_id=destination.pk,
            actor=self.user,
            amount_minor=50000,
            occurred_at=datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            idempotency_key="original-transfer-002",
        )
        kwargs = {
            "transaction_id": transfer["outgoing"].pk,
            "actor": self.user,
            "idempotency_key": "reverse-transfer-002",
        }
        first = FinanceReversalService.reverse_transfer(**kwargs)
        replay = FinanceReversalService.reverse_transfer(**kwargs)
        self.assertEqual(first["outgoing"].pk, replay["outgoing"].pk)
        self.assertEqual(first["incoming"].pk, replay["incoming"].pk)

    def test_paired_transfer_cannot_be_reversed_twice_with_new_key(self):
        from apps.finance.services.transfer_service import FinanceTransferService

        destination = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="One-time savings",
        )
        transfer = FinanceTransferService.create_transfer(
            source_account_id=self.account.pk,
            destination_account_id=destination.pk,
            actor=self.user,
            amount_minor=50000,
            occurred_at=datetime(2026, 11, 29, 10, tzinfo=timezone.utc),
            idempotency_key="original-transfer-003",
        )
        FinanceReversalService.reverse_transfer(
            transaction_id=transfer["outgoing"].pk,
            actor=self.user,
            idempotency_key="reverse-transfer-003",
        )
        with self.assertRaises(ConflictException):
            FinanceReversalService.reverse_transfer(
                transaction_id=transfer["incoming"].pk,
                actor=self.user,
                idempotency_key="reverse-transfer-004",
            )
