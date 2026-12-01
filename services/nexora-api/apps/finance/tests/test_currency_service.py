from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.finance.currency import (
    currency_exponent,
    decimal_to_minor,
    normalize_currency,
)
from apps.finance.services.statement_csv_service import FinanceStatementCSVService
from apps.finance.services.statement_ofx_service import FinanceStatementOFXService


class FinanceCurrencyServiceTests(SimpleTestCase):
    def test_currency_exponents_cover_zero_two_and_three_decimal_currencies(self):
        self.assertEqual(currency_exponent("IDR"), 0)
        self.assertEqual(currency_exponent("USD"), 2)
        self.assertEqual(currency_exponent("KWD"), 3)

    def test_minor_unit_conversion_uses_currency_precision(self):
        self.assertEqual(decimal_to_minor("1250", "IDR"), 1250)
        self.assertEqual(decimal_to_minor("12.50", "USD"), 1250)
        self.assertEqual(decimal_to_minor("1.234", "KWD"), 1234)

    def test_minor_unit_conversion_rejects_excess_precision_and_unknown_currency(self):
        with self.assertRaises(ValueError):
            decimal_to_minor("1.001", "USD")
        with self.assertRaises(ValueError):
            normalize_currency("XXX")

    def test_minor_unit_conversion_rejects_non_finite_amounts(self):
        for value in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                decimal_to_minor(value, "USD")

    def test_csv_preview_converts_decimal_amounts_to_minor_units(self):
        result = FinanceStatementCSVService.preview(
            csv_text="""Date,Amount,Direction
2026-11-30,12.50,Debit
""",
            mapping={"date": "Date", "amount": "Amount", "direction": "Direction"},
            currency="USD",
        )
        self.assertTrue(result["can_import"])
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["rows"][0]["amount_minor"], 1250)

    def test_ofx_preview_accepts_expected_currency_and_preserves_minor_units(self):
        ofx = """<OFX><CURDEF>USD
<BANKTRANLIST>
<STMTTRN><DTPOSTED>20261130120000<TRNAMT>-12.50<FITID>USD-1<NAME>Card payment
</BANKTRANLIST></OFX>"""
        result = FinanceStatementOFXService.preview(ofx_text=ofx, expected_currency="USD")
        self.assertTrue(result["can_import"])
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["rows"][0]["amount_minor"], 1250)

    def test_ofx_preview_rejects_currency_mismatch(self):
        ofx = "<OFX><CURDEF>USD<BANKTRANLIST><STMTTRN><DTPOSTED>20261130<TRNAMT>1<FITID>1</BANKTRANLIST></OFX>"
        with self.assertRaises(ValidationError):
            FinanceStatementOFXService.preview(ofx_text=ofx, expected_currency="IDR")

    def test_csv_preview_rejects_non_finite_amounts(self):
        result = FinanceStatementCSVService.preview(
            csv_text="""Date,Amount,Direction
2026-11-30,NaN,Debit
""",
            mapping={"date": "Date", "amount": "Amount", "direction": "Direction"},
            currency="USD",
        )
        self.assertFalse(result["can_import"])
        self.assertEqual(result["error_count"], 1)
