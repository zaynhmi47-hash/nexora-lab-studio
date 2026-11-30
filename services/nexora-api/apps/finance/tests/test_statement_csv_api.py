from rest_framework.test import APITestCase

from apps.finance.models import FinanceAccount, FinanceStatementImport, FinanceStatementLine
from apps.identity.models import NexoraUser


class FinanceStatementCSVAPITests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="csv-import-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="csv-import-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="CSV import bank",
            account_type=FinanceAccount.AccountType.BANK,
        )
        self.client.force_authenticate(user=self.user)
        self.preview_url = f"/api/v1/finance/accounts/{self.account.pk}/statement-imports/csv-preview/"
        self.import_url = f"/api/v1/finance/accounts/{self.account.pk}/statement-imports/csv/"
        self.csv_text = (
            "Date,Debit,Credit,Description,Reference\n"
            "2026-11-29,125000,,Supplier payment,REF-001\n"
            "2026-11-30,,50000,Customer receipt,REF-002\n"
        )
        self.mapping = {
            "date": "Date",
            "debit_amount": "Debit",
            "credit_amount": "Credit",
            "description": "Description",
            "reference": "Reference",
        }

    def test_preview_is_read_only_and_returns_normalized_totals(self):
        response = self.client.post(
            self.preview_url,
            {"csv_text": self.csv_text, "mapping": self.mapping},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.data["data"]
        self.assertTrue(payload["can_import"])
        self.assertEqual(payload["debit_total_minor"], 125000)
        self.assertEqual(payload["credit_total_minor"], 50000)
        self.assertEqual(payload["net_movement_minor"], -75000)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)
        self.assertEqual(FinanceStatementLine.objects.count(), 0)

    def test_import_reparses_csv_and_persists_normalized_rows(self):
        response = self.client.post(
            self.import_url,
            {
                "csv_text": self.csv_text,
                "mapping": self.mapping,
                "source_name": "Bank CSV",
                "external_account_ref": "BANK-123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["data"]["imported_count"], 2)
        self.assertEqual(FinanceStatementImport.objects.count(), 1)
        lines = list(FinanceStatementLine.objects.order_by("transaction_date"))
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0].direction, "expense")
        self.assertEqual(lines[0].amount_minor, 125000)
        self.assertEqual(lines[1].direction, "income")
        self.assertEqual(lines[1].amount_minor, 50000)

    def test_repeated_identical_import_returns_existing_batch(self):
        payload = {
            "csv_text": self.csv_text,
            "mapping": self.mapping,
            "source_name": "Bank CSV",
            "external_account_ref": "BANK-123",
        }
        first = self.client.post(self.import_url, payload, format="json")
        second = self.client.post(self.import_url, payload, format="json")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertFalse(first.data["data"]["replayed"])
        self.assertTrue(second.data["data"]["replayed"])
        self.assertEqual(first.data["data"]["import"]["id"], second.data["data"]["import"]["id"])
        self.assertEqual(FinanceStatementImport.objects.count(), 1)
        self.assertEqual(FinanceStatementLine.objects.count(), 2)

    def test_csv_import_idempotency_key_replays_the_same_batch(self):
        payload = {
            "csv_text": self.csv_text,
            "mapping": self.mapping,
            "source_name": "Bank CSV",
            "external_account_ref": "BANK-123",
            "idempotency_key": "mobile-import-attempt-001",
        }
        first = self.client.post(self.import_url, payload, format="json")
        second = self.client.post(self.import_url, payload, format="json")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertFalse(first.data["data"]["replayed"])
        self.assertTrue(second.data["data"]["replayed"])
        self.assertEqual(first.data["data"]["import"]["id"], second.data["data"]["import"]["id"])
        self.assertEqual(FinanceStatementImport.objects.count(), 1)
        self.assertEqual(FinanceStatementLine.objects.count(), 2)

    def test_csv_import_idempotency_key_rejects_different_payload(self):
        payload = {
            "csv_text": self.csv_text,
            "mapping": self.mapping,
            "source_name": "Bank CSV",
            "idempotency_key": "mobile-import-attempt-002",
        }
        first = self.client.post(self.import_url, payload, format="json")
        changed = dict(payload, csv_text=self.csv_text.replace("125000", "126000"))
        second = self.client.post(self.import_url, changed, format="json")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(FinanceStatementImport.objects.count(), 1)
        self.assertEqual(FinanceStatementLine.objects.count(), 2)

    def test_import_rejects_invalid_rows_without_creating_a_batch(self):
        invalid_csv = "Date,Debit,Credit\n2026-11-29,1000,2000\n"
        response = self.client.post(
            self.import_url,
            {
                "csv_text": invalid_csv,
                "mapping": self.mapping,
                "source_name": "Invalid bank CSV",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)
        self.assertEqual(FinanceStatementLine.objects.count(), 0)

    def test_owner_can_cancel_unmatched_import_batch_and_audit_rows(self):
        imported = self.client.post(
            self.import_url,
            {
                "csv_text": self.csv_text,
                "mapping": self.mapping,
                "source_name": "Bank CSV",
            },
            format="json",
        )
        self.assertEqual(imported.status_code, 201, imported.data)
        import_id = imported.data["data"]["import"]["id"]
        cancel_url = f"/api/v1/finance/accounts/{self.account.pk}/statement-imports/{import_id}/cancel/"
        response = self.client.post(
            cancel_url,
            {"reason": "Wrong statement file selected."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["import"]["status"], "cancelled")
        self.assertEqual(response.data["data"]["cancelled_count"], 2)
        self.assertEqual(
            FinanceStatementLine.objects.filter(status=FinanceStatementLine.Status.IGNORED).count(),
            2,
        )
        self.assertEqual(
            FinanceStatementLine.objects.filter(events__event_type="batch_cancelled").distinct().count(),
            2,
        )

    def test_other_user_cannot_cancel_an_import_batch(self):
        imported = self.client.post(
            self.import_url,
            {
                "csv_text": self.csv_text,
                "mapping": self.mapping,
                "source_name": "Bank CSV",
            },
            format="json",
        )
        self.assertEqual(imported.status_code, 201, imported.data)
        import_id = imported.data["data"]["import"]["id"]
        self.client.force_authenticate(user=self.other_user)
        cancel_url = f"/api/v1/finance/accounts/{self.account.pk}/statement-imports/{import_id}/cancel/"
        response = self.client.post(
            cancel_url,
            {"reason": "Unauthorized attempt."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(FinanceStatementImport.objects.get(pk=import_id).status, "reconciling")

    def test_user_cannot_preview_or_import_another_users_account(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(
            self.preview_url,
            {"csv_text": self.csv_text, "mapping": self.mapping},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)
