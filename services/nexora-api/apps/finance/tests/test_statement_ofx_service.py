from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.finance.services.statement_ofx_service import FinanceStatementOFXService


SAMPLE_OFX = """OFXHEADER:100
DATA:OFXSGML
VERSION:102
<OFX>
<BANKMSGSRSV1>
<STMTTRNRS>
<STMTRS>
<CURDEF>IDR
<BANKTRANLIST>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261129120000[-5:EST]
<TRNAMT>-125000.00
<FITID>FIT-001
<NAME>Supplier payment
<MEMO>November supplier invoice
<REFNUM>REF-001
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261130103000[-5:EST]
<TRNAMT>50000
<FITID>FIT-002
<NAME>Customer receipt
<MEMO>Invoice paid
</BANKTRANLIST>
</STMTRS>
</STMTTRNRS>
</BANKMSGSRSV1>
</OFX>
"""


class FinanceStatementOFXServiceTests(SimpleTestCase):
    def test_parses_debits_credits_and_stable_external_ids(self):
        result = FinanceStatementOFXService.preview(ofx_text=SAMPLE_OFX)

        self.assertTrue(result["can_import"])
        self.assertEqual(result["row_count"], 2)
        self.assertEqual(result["debit_total_minor"], 125000)
        self.assertEqual(result["credit_total_minor"], 50000)
        self.assertEqual(result["net_movement_minor"], -75000)
        self.assertEqual(result["rows"][0]["direction"], "expense")
        self.assertEqual(result["rows"][0]["external_id"], "FIT-001")
        self.assertEqual(result["rows"][0]["description"], "November supplier invoice")
        self.assertEqual(result["rows"][1]["direction"], "income")
        self.assertEqual(result["rows"][1]["external_id"], "FIT-002")

    def test_rejects_non_idr_currency_until_multi_currency_ledger_is_supported(self):
        with self.assertRaises(ValidationError):
            FinanceStatementOFXService.preview(ofx_text=SAMPLE_OFX.replace("CURDEF>IDR", "CURDEF>USD"))

    def test_rejects_documents_without_ofx_root_or_transactions(self):
        with self.assertRaises(ValidationError):
            FinanceStatementOFXService.preview(ofx_text="<html>not a bank statement</html>")
        with self.assertRaises(ValidationError):
            FinanceStatementOFXService.preview(ofx_text="<OFX><BANKTRANLIST></BANKTRANLIST></OFX>")

    def test_reports_invalid_transaction_rows_without_importing_them(self):
        invalid = SAMPLE_OFX.replace("<TRNAMT>-125000.00", "<TRNAMT>not-a-number")
        result = FinanceStatementOFXService.preview(ofx_text=invalid)

        self.assertFalse(result["can_import"])
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["errors"][0]["row"], 1)

    def test_enforces_payload_size_limit(self):
        with self.assertRaises(ValidationError):
            FinanceStatementOFXService.preview(ofx_text="<OFX>" + (" " * (2 * 1024 * 1024)) + "</OFX>")
