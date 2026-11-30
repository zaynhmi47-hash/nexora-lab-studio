from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.finance.services.statement_csv_service import FinanceStatementCSVService


class FinanceStatementCSVServiceTests(SimpleTestCase):
    def setUp(self):
        self.mapping = {
            "date": "Tanggal",
            "amount": "Nominal",
            "direction": "Jenis",
            "description": "Keterangan",
            "reference": "Referensi",
            "external_id": "ID Transaksi",
        }

    def test_preview_normalizes_indonesian_bank_rows(self):
        csv_text = (
            "Tanggal,Nominal,Jenis,Keterangan,Referensi,ID Transaksi\n"
            "29/11/2026,1.250.000,Debit,Pembelian bahan,REF-1,TX-1\n"
            "30/11/2026,750000,Kredit,Pembayaran pelanggan,REF-2,TX-2\n"
        )
        result = FinanceStatementCSVService.preview(csv_text=csv_text, mapping=self.mapping)
        self.assertTrue(result["can_import"])
        self.assertEqual(result["valid_count"], 2)
        self.assertEqual(result["rows"][0]["amount_minor"], 1250000)
        self.assertEqual(result["rows"][0]["direction"], "expense")
        self.assertEqual(result["rows"][1]["direction"], "income")
        self.assertEqual(result["rows"][1]["external_id"], "TX-2")
        self.assertEqual(result["debit_total_minor"], 1250000)
        self.assertEqual(result["credit_total_minor"], 750000)

    def test_preview_accepts_decimal_separator_mapping(self):
        mapping = {
            "date": "Tanggal", "amount": "Nominal", "direction": "Jenis",
            "decimal_separator": ",", "thousands_separator": ".",
        }
        csv_text = 'Tanggal,Nominal,Jenis\n29/11/2026,"1250,00",Debit\n'
        result = FinanceStatementCSVService.preview(csv_text=csv_text, mapping=mapping)
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["rows"][0]["amount_minor"], 1250)

    def test_preview_supports_separate_debit_and_credit_columns(self):
        mapping = {"date": "Tanggal", "debit_amount": "Debit", "credit_amount": "Kredit"}
        csv_text = (
            "Tanggal,Debit,Kredit\n"
            "29/11/2026,125000,\n"
            "30/11/2026,,75000\n"
            "01/12/2026,0,0\n"
        )
        result = FinanceStatementCSVService.preview(csv_text=csv_text, mapping=mapping)
        self.assertFalse(result["can_import"])
        self.assertEqual(result["valid_count"], 2)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["rows"][0]["direction"], "expense")
        self.assertEqual(result["rows"][1]["direction"], "income")
        self.assertEqual(result["debit_total_minor"], 125000)
        self.assertEqual(result["credit_total_minor"], 75000)

    def test_preview_validates_opening_and_closing_balance(self):
        mapping = {
            "date": "Date", "debit_amount": "Debit", "credit_amount": "Credit",
            "opening_balance": "1000000", "closing_balance": "925000",
        }
        csv_text = "Date,Debit,Credit\n2026-11-29,125000,\n2026-11-30,,50000\n"
        result = FinanceStatementCSVService.preview(csv_text=csv_text, mapping=mapping)
        self.assertTrue(result["can_import"])
        self.assertEqual(result["balance_check"]["expected_closing_balance_minor"], 925000)
        self.assertTrue(result["balance_check"]["is_balanced"])

    def test_preview_blocks_import_when_statement_balance_does_not_reconcile(self):
        mapping = {
            "date": "Date", "debit_amount": "Debit", "credit_amount": "Credit",
            "opening_balance": "1000000", "closing_balance": "900000",
        }
        result = FinanceStatementCSVService.preview(
            csv_text="Date,Debit,Credit\n2026-11-29,125000,\n2026-11-30,,50000\n",
            mapping=mapping,
        )
        self.assertFalse(result["can_import"])
        self.assertEqual(result["balance_check"]["difference_minor"], -25000)

    def test_preview_reports_invalid_rows_without_partial_import_permission(self):
        result = FinanceStatementCSVService.preview(
            csv_text="Tanggal,Nominal,Jenis\ninvalid,0,Debit\n",
            mapping={"date": "Tanggal", "amount": "Nominal", "direction": "Jenis"},
        )
        self.assertFalse(result["can_import"])
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["errors"][0]["row"], 2)

    def test_preview_reports_extra_csv_columns_as_row_errors(self):
        csv_text = "Tanggal,Nominal,Jenis\\n29/11/2026,1000,Debit,unexpected-value\\n"
        result = FinanceStatementCSVService.preview(
            csv_text=csv_text,
            mapping={"date": "Tanggal", "amount": "Nominal", "direction": "Jenis"},
        )
        self.assertFalse(result["can_import"])
        self.assertEqual(result["valid_count"], 0)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["errors"][0]["row"], 2)
        self.assertIn("more values", result["errors"][0]["message"])

    def test_preview_rejects_missing_required_mapping(self):
        with self.assertRaises(ValidationError):
            FinanceStatementCSVService.preview(
                csv_text="Tanggal,Nominal\n29/11/2026,1000\n",
                mapping={"date": "Tanggal", "amount": "Nominal"},
            )

    def test_preview_rejects_unsupported_direction(self):
        result = FinanceStatementCSVService.preview(
            csv_text="Tanggal,Nominal,Jenis\n29/11/2026,1000,unknown\n",
            mapping={"date": "Tanggal", "amount": "Nominal", "direction": "Jenis"},
        )
        self.assertFalse(result["can_import"])
        self.assertIn("Unsupported direction", result["errors"][0]["message"])

    def test_preview_detects_semicolon_delimited_csv(self):
        csv_text = (
            "Tanggal;Nominal;Jenis;Keterangan\n"
            "29/11/2026;125000;Debit;Pembelian\n"
        )
        result = FinanceStatementCSVService.preview(csv_text=csv_text, mapping={
            "date": "Tanggal", "amount": "Nominal", "direction": "Jenis",
            "description": "Keterangan",
        })
        self.assertTrue(result["can_import"])
        self.assertEqual(result["rows"][0]["amount_minor"], 125000)
