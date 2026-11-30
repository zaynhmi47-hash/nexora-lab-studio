"""Currency metadata and safe minor-unit helpers for Finance.

Amounts are stored as integer minor units. No FX conversion is performed here.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CURRENCY_EXPONENTS = {
    "IDR": 0, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "SGD": 2,
    "AUD": 2, "CAD": 2, "CHF": 2, "CNY": 2, "INR": 2, "KRW": 0,
    "THB": 2, "MYR": 2, "PHP": 2, "VND": 0, "AED": 2, "SAR": 2,
    "NZD": 2, "HKD": 2, "KWD": 3, "BHD": 3, "OMR": 3,
}

def normalize_currency(value: str) -> str:
    code = (value or "").strip().upper()
    if code not in CURRENCY_EXPONENTS:
        raise ValueError(f"Unsupported ISO currency code: {code or 'empty'}")
    return code

def currency_exponent(code: str) -> int:
    return CURRENCY_EXPONENTS[normalize_currency(code)]

def decimal_to_minor(value: str | Decimal, currency: str) -> int:
    exponent = currency_exponent(currency)
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid decimal value.") from exc
    if not amount.is_finite():
        raise ValueError("Amount must be finite.")
    if not amount.is_finite():
        raise ValueError("Amount must be finite.")
    scale = Decimal(10) ** exponent
    try:
        quantized = amount.quantize(Decimal(1) / scale, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Amount is outside the supported precision range.") from exc
    if quantized != amount:
        raise ValueError(f"{currency} supports at most {exponent} decimal places.")
    return int(quantized * scale)
