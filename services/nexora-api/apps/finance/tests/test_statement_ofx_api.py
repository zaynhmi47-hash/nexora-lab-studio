from rest_framework.test import APITestCase

from apps.finance.models import FinanceAccount, FinanceReconciliationEvent, FinanceStatementImport, FinanceStatementLine
from apps.identity.models import NexoraUser


SAMPLE_OFX = """OFXHEADER:100
DATA:OFXSGML
VERSION:102
<OFX>
<BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>IDR
<BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261129120000<TRNAMT>-125000<FITID>FIT-001<NAME>Supplier payment
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261130103000<TRNAMT>50000<FITID>FIT-002<NAME>Customer receipt
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1>
</OFX>
"""


class FinanceStatementOFXAPITests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="ofx-import-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="ofx-import-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="OFX bank account",
            account_type=FinanceAccount.AccountType.BANK,
        )
        self.client.force_authenticate(user=self.user)
        base = f"/api/v1/finance/accounts/{self.account.pk}/statement-imports/"
        self.preview_url = base + "ofx-preview/"
        self.import_url = base + "ofx/"

    def test_preview_is_read_only_and_import_is_idempotent(self):
        preview = self.client.post(self.preview_url, {"ofx_text": SAMPLE_OFX}, format="json")
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["data"]["valid_count"], 2)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)

        payload = {
            "ofx_text": SAMPLE_OFX,
            "source_name": "Bank OFX",
            "external_account_ref": "BANK-OFX-001",
            "idempotency_key": "ofx-import-attempt-001",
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
        self.assertEqual(FinanceReconciliationEvent.objects.count(), 2)

    def test_invalid_ofx_does_not_create_a_batch(self):
        response = self.client.post(
            self.import_url,
            {"ofx_text": "<OFX><BANKTRANLIST></BANKTRANLIST></OFX>", "source_name": "Invalid OFX"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)

    def test_another_user_cannot_preview_or_import_the_account(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(self.preview_url, {"ofx_text": SAMPLE_OFX}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(FinanceStatementImport.objects.count(), 0)
