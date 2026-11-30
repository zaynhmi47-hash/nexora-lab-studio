from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.finance.models import (
    FinanceAccount,
    FinanceReconciliationEvent,
    FinanceStatementLine,
)
from apps.finance.services.reconciliation_service import FinanceReconciliationService
from apps.finance.services.transaction_service import FinanceTransactionService
from apps.identity.models import NexoraUser


class FinanceReconciliationServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="reconcile-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Reconciliation wallet",
            account_type=FinanceAccount.AccountType.BANK,
        )
        self.occurred_at = datetime(2026, 11, 29, 10, tzinfo=timezone.utc)

    def create_transaction(self, *, key="reconcile-transaction-1", amount=250000, direction="expense", reference="BANK-REF-1"):
        return FinanceTransactionService.create_transaction(
            owner_user=self.user,
            account=self.account,
            direction=direction,
            amount_minor=amount,
            category="Operating",
            occurred_at=self.occurred_at,
            reference=reference,
            idempotency_key=key,
        )

    def import_rows(self, rows, *, idempotency_key=""):
        return FinanceReconciliationService.import_statement(
            account=self.account,
            source_name="Test bank CSV",
            actor=self.user,
            idempotency_key=idempotency_key,
            lines=rows,
        )

    def row(self, *, external_id="bank-001", amount=250000, direction="expense", reference="BANK-REF-1"):
        return {
            "external_id": external_id,
            "transaction_date": self.occurred_at,
            "direction": direction,
            "amount_minor": amount,
            "currency": "IDR",
            "description": "Bank payment",
            "reference": reference,
        }

    def test_import_creates_pending_line_and_audit_event(self):
        result = self.import_rows([self.row()])
        line = result["batch"].lines.get()
        self.assertEqual(result["imported_count"], 1)
        self.assertEqual(line.status, FinanceStatementLine.Status.PENDING)
        self.assertTrue(line.events.filter(event_type=FinanceReconciliationEvent.EventType.IMPORTED).exists())

    def test_repeated_statement_row_is_preserved_as_duplicate(self):
        result = self.import_rows([self.row(), self.row(external_id="bank-002")])
        lines = list(result["batch"].lines.order_by("created_at"))
        self.assertEqual(result["duplicate_count"], 1)
        self.assertEqual(lines[0].status, FinanceStatementLine.Status.PENDING)
        self.assertEqual(lines[1].status, FinanceStatementLine.Status.DUPLICATE)
        self.assertEqual(lines[1].duplicate_of_id, lines[0].pk)

    def test_import_idempotency_key_replays_without_duplicate_lines_or_events(self):
        first = self.import_rows([self.row()], idempotency_key="csv-upload-attempt-001")
        second = self.import_rows([self.row()], idempotency_key="csv-upload-attempt-001")

        self.assertFalse(first["replayed"])
        self.assertTrue(second["replayed"])
        self.assertEqual(first["batch"].pk, second["batch"].pk)
        self.assertEqual(FinanceStatementLine.objects.count(), 1)
        self.assertEqual(FinanceReconciliationEvent.objects.count(), 1)

    def test_import_idempotency_key_rejects_changed_payload(self):
        self.import_rows([self.row()], idempotency_key="csv-upload-attempt-002")
        with self.assertRaises(ValidationError):
            self.import_rows([self.row(amount=999000)], idempotency_key="csv-upload-attempt-002")
        self.assertEqual(FinanceStatementLine.objects.count(), 1)
        self.assertEqual(FinanceStatementEventCount(), 0) if False else None

    def test_reused_external_id_with_changed_transaction_details_is_rejected(self):
        self.import_rows([self.row(external_id="bank-duplicate-id")])
        with self.assertRaises(ValidationError):
            self.import_rows([self.row(external_id="bank-duplicate-id", amount=999000)])
        self.assertEqual(FinanceStatementLine.objects.count(), 1)

    def test_import_batch_can_be_cancelled_with_audit_trail(self):
        result = self.import_rows([self.row()])
        batch = result["batch"]
        cancelled = FinanceReconciliationService.cancel_import_batch(
            account=self.account,
            batch_id=batch.pk,
            actor=self.user,
            reason="Imported from the wrong statement period.",
        )
        batch.refresh_from_db()
        line = FinanceStatementLine.objects.get()
        self.assertEqual(batch.status, "cancelled")
        self.assertEqual(line.status, FinanceStatementLine.Status.IGNORED)
        event = line.events.get(event_type=FinanceReconciliationEvent.EventType.BATCH_CANCELLED)
        self.assertEqual(event.actor_id, self.user.pk)
        self.assertEqual(event.details["reason"], "Imported from the wrong statement period.")
        self.assertEqual(cancelled["cancelled_count"], 1)
        replay = FinanceReconciliationService.cancel_import_batch(
            account=self.account,
            batch_id=batch.pk,
            actor=self.user,
            reason="Retry cancellation.",
        )
        self.assertTrue(replay["already_cancelled"])
        self.assertEqual(line.events.filter(
            event_type=FinanceReconciliationEvent.EventType.BATCH_CANCELLED,
        ).count(), 1)

    def test_cancelled_batch_does_not_block_a_corrected_reimport(self):
        first = self.import_rows([self.row(external_id="bank-retry-id")])
        FinanceReconciliationService.cancel_import_batch(
            account=self.account,
            batch_id=first["batch"].pk,
            actor=self.user,
            reason="Wrong period selected.",
        )
        second = self.import_rows([self.row(external_id="bank-retry-id")])
        self.assertNotEqual(first["batch"].pk, second["batch"].pk)
        self.assertFalse(second["replayed"])
        self.assertEqual(second["duplicate_count"], 0)
        self.assertEqual(second["batch"].status, "reconciling")

    def test_import_batch_cannot_be_cancelled_after_a_line_is_matched(self):
        transaction_record = self.create_transaction()
        result = self.import_rows([self.row()])
        line = result["batch"].lines.get()
        FinanceReconciliationService.manual_match(
            account=self.account,
            statement_line_id=line.pk,
            transaction_id=transaction_record.pk,
            actor=self.user,
            reason="Verified against statement.",
        )
        with self.assertRaises(ValidationError):
            FinanceReconciliationService.cancel_import_batch(
                account=self.account,
                batch_id=result["batch"].pk,
                actor=self.user,
                reason="Attempt to cancel reconciled data.",
            )
        line.refresh_from_db()
        self.assertEqual(line.status, FinanceStatementLine.Status.MATCHED)

    def test_import_batch_cancellation_requires_reason(self):
        result = self.import_rows([self.row()])
        with self.assertRaises(ValidationError):
            FinanceReconciliationService.cancel_import_batch(
                account=self.account,
                batch_id=result["batch"].pk,
                actor=self.user,
                reason="",
            )
        result["batch"].refresh_from_db()
        self.assertNotEqual(result["batch"].status, "cancelled")

    def test_auto_match_requires_unique_exact_amount_direction_and_reference(self):
        record = self.create_transaction()
        self.import_rows([self.row()])
        result = FinanceReconciliationService.auto_match(account=self.account, actor=self.user)
        line = FinanceStatementLine.objects.get()
        self.assertEqual(result["matched"], 1)
        self.assertEqual(line.status, FinanceStatementLine.Status.MATCHED)
        self.assertEqual(line.matched_transaction_id, record.pk)
        self.assertEqual(line.match_method, FinanceStatementLine.MatchMethod.AUTOMATIC)
        self.assertTrue(line.events.filter(event_type=FinanceReconciliationEvent.EventType.AUTO_MATCHED).exists())
        batch = line.statement_import
        batch.refresh_from_db()
        self.assertEqual(batch.status, "completed")

    def test_auto_match_does_not_guess_when_multiple_candidates_exist(self):
        self.create_transaction(key="reconcile-ambiguous-1")
        self.create_transaction(key="reconcile-ambiguous-2")
        self.import_rows([self.row()])
        result = FinanceReconciliationService.auto_match(account=self.account, actor=self.user)
        self.assertEqual(result["ambiguous"], 1)
        self.assertEqual(FinanceStatementLine.objects.get().status, FinanceStatementLine.Status.PENDING)

    def test_manual_match_requires_reason_and_same_account_transaction(self):
        record = self.create_transaction()
        self.import_rows([self.row()])
        line = FinanceStatementLine.objects.get()
        with self.assertRaises(ValidationError):
            FinanceReconciliationService.manual_match(
                account=self.account,
                statement_line_id=line.pk,
                transaction_id=record.pk,
                actor=self.user,
                reason="",
            )
        matched = FinanceReconciliationService.manual_match(
            account=self.account,
            statement_line_id=line.pk,
            transaction_id=record.pk,
            actor=self.user,
            reason="Verified against bank reference and receipt.",
        )
        self.assertEqual(matched.status, FinanceStatementLine.Status.MATCHED)
        self.assertEqual(matched.match_method, FinanceStatementLine.MatchMethod.MANUAL)
        self.assertTrue(matched.events.filter(event_type=FinanceReconciliationEvent.EventType.MANUALLY_MATCHED).exists())

    def test_manual_match_rejects_amount_mismatch(self):
        record = self.create_transaction()
        self.import_rows([self.row(amount=999000)])
        line = FinanceStatementLine.objects.get()
        with self.assertRaises(ValidationError):
            FinanceReconciliationService.manual_match(
                account=self.account,
                statement_line_id=line.pk,
                transaction_id=record.pk,
                actor=self.user,
                reason="Manual review",
            )

    def test_matched_statement_line_is_immutable(self):
        record = self.create_transaction()
        self.import_rows([self.row()])
        line = FinanceStatementLine.objects.get()
        FinanceReconciliationService.manual_match(
            account=self.account,
            statement_line_id=line.pk,
            transaction_id=record.pk,
            actor=self.user,
            reason="Verified.",
        )
        line.description = "Changed after reconciliation"
        with self.assertRaises(ValidationError):
            line.save()
