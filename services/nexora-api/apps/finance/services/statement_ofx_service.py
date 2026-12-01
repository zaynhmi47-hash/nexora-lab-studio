import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.finance.currency import decimal_to_minor, normalize_currency


MAX_OFX_BYTES = 2 * 1024 * 1024
MAX_OFX_ROWS = 5000


class FinanceStatementOFXService:
    """Parse bank-exported OFX/QFX transaction blocks into the shared statement contract."""

    @staticmethod
    def _tag_value(block, tag):
        match = re.search(
            rf"<{tag}>([^<\r\n]*)",
            block,
            flags=re.IGNORECASE,
        )
        return match.group(1).strip() if match else ""

    @classmethod
    def preview(cls, *, ofx_text, expected_currency="IDR"):
        if not isinstance(ofx_text, str) or not ofx_text.strip():
            raise ValidationError({"ofx_text": "OFX/QFX content is required."})
        if len(ofx_text.encode("utf-8")) > MAX_OFX_BYTES:
            raise ValidationError({"ofx_text": "OFX/QFX content exceeds the 2 MB limit."})
        if not re.search(r"<OFX(?:\s|>)", ofx_text, flags=re.IGNORECASE):
            raise ValidationError({"ofx_text": "The file does not contain an OFX document root."})

        try:
            expected_currency = normalize_currency(expected_currency)
            statement_currency = normalize_currency(cls._tag_value(ofx_text, "CURDEF") or expected_currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if statement_currency != expected_currency:
            raise ValidationError({
                "currency": f"Statement currency {statement_currency} does not match account currency {expected_currency}."
            })

        blocks = re.findall(
            r"<STMTTRN>(.*?)(?=<STMTTRN>|</BANKTRANLIST>|</STMTTRN>)",
            ofx_text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not blocks:
            raise ValidationError({"ofx_text": "No statement transactions were found."})
        if len(blocks) > MAX_OFX_ROWS:
            raise ValidationError({"ofx_text": "OFX/QFX import is limited to 5,000 transactions."})

        rows = []
        errors = []
        debit_total = credit_total = 0
        for index, block in enumerate(blocks, start=1):
            try:
                raw_date = cls._tag_value(block, "DTPOSTED")
                raw_amount = cls._tag_value(block, "TRNAMT")
                if len(raw_date) < 8:
                    raise ValueError("Posted date is missing or invalid.")
                parsed_date = datetime.strptime(raw_date[:14].ljust(14, "0"), "%Y%m%d%H%M%S")
                parsed_date = timezone.make_aware(parsed_date, timezone.get_current_timezone())
                try:
                    amount = abs(Decimal(raw_amount))
                except InvalidOperation as exc:
                    raise ValueError("Transaction amount is not a valid decimal value.") from exc
                if not raw_amount or not amount.is_finite() or amount <= 0:
                    raise ValueError("Transaction amount must be a finite value greater than zero.")
                try:
                    amount_minor = decimal_to_minor(amount, statement_currency)
                except ValueError as exc:
                    raise ValueError(str(exc)) from exc
                direction = "expense" if raw_amount.startswith("-") else "income"
                debit_total += amount_minor if direction == "expense" else 0
                credit_total += amount_minor if direction == "income" else 0
                name = cls._tag_value(block, "NAME")
                memo = cls._tag_value(block, "MEMO")
                rows.append({
                    "transaction_date": parsed_date.isoformat(),
                    "direction": direction,
                    "amount_minor": amount_minor,
                    "currency": statement_currency,
                    "description": (memo or name)[:500],
                    "reference": cls._tag_value(block, "REFNUM")[:150],
                    "external_id": cls._tag_value(block, "FITID")[:150],
                })
            except (ValueError, OverflowError) as exc:
                errors.append({"row": index, "message": str(exc)})

        return {
            "headers": ["DTPOSTED", "TRNAMT", "FITID", "NAME", "MEMO", "REFNUM"],
            "preview": rows[:20],
            "rows": rows,
            "row_count": len(blocks),
            "valid_count": len(rows),
            "error_count": len(errors),
            "errors": errors[:100],
            "debit_total_minor": debit_total,
            "credit_total_minor": credit_total,
            "net_movement_minor": credit_total - debit_total,
            "balance_check": None,
            "currency": statement_currency,
            "can_import": bool(rows) and not errors,
        }
