import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.finance.currency import currency_exponent, decimal_to_minor, normalize_currency


MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 5000


class FinanceStatementCSVService:
    DIRECTION_MAP = {
        "debit": "expense", "debet": "expense", "db": "expense", "d": "expense", "expense": "expense",
        "out": "expense", "outgoing": "expense", "keluar": "expense", "pengeluaran": "expense",
        "credit": "income", "kredit": "income", "cr": "income", "c": "income", "k": "income", "income": "income",
        "in": "income", "incoming": "income", "masuk": "income", "pemasukan": "income",
    }

    @staticmethod
    def _parse_date(value, date_format=""):
        value = (value or "").strip()
        if not value:
            raise ValueError("Transaction date is empty.")
        if date_format:
            parsed = datetime.strptime(value, date_format)
        else:
            parsed = None
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                for pattern in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                    try:
                        parsed = datetime.strptime(value, pattern)
                        break
                    except ValueError:
                        continue
            if parsed is None:
                raise ValueError("Unsupported date format; provide date_format in the mapping.")
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
        return parsed

    @staticmethod
    def _parse_amount(value, decimal_separator="", thousands_separator="", *, allow_zero=False, currency="IDR"):
        raw = (str(value) if value is not None else "").strip().replace(" ", "")
        if not raw:
            if allow_zero:
                return 0
            raise ValueError("Amount is empty.")
        negative = raw.startswith("(") and raw.endswith(")")
        raw = raw.strip("()")
        if decimal_separator:
            if thousands_separator:
                raw = raw.replace(thousands_separator, "")
            if decimal_separator != ".":
                raw = raw.replace(decimal_separator, ".")
        else:
            max_fraction = currency_exponent(currency)
            comma, dot = raw.rfind(","), raw.rfind(".")
            if comma >= 0 and dot >= 0:
                decimal = "," if comma > dot else "."
                raw = raw.replace("." if decimal == "," else ",", "").replace(decimal, ".")
            elif comma >= 0:
                tail = raw.rsplit(",", 1)[-1]
                raw = raw.replace(",", "." if 1 <= len(tail) <= max(max_fraction, 1) else "")
            elif dot >= 0:
                tail = raw.rsplit(".", 1)[-1]
                if not (1 <= len(tail) <= max(max_fraction, 1)):
                    raw = raw.replace(".", "")
        try:
            amount = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError("Amount is not a valid number.") from exc
        if negative:
            amount = -amount
        if not amount.is_finite():
            raise ValueError("Amount must be finite.")
        if amount < 0 or (amount == 0 and not allow_zero):
            raise ValueError("Amount must be greater than zero.")
        try:
            return decimal_to_minor(amount, currency)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @classmethod
    def preview(cls, *, csv_text, mapping, currency="IDR"):
        try:
            currency = normalize_currency(currency)
        except ValueError as exc:
            raise ValidationError({"currency": str(exc)}) from exc
        if not isinstance(csv_text, str) or not csv_text.strip():
            raise ValidationError({"csv_text": "CSV content is required."})
        if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
            raise ValidationError({"csv_text": "CSV content exceeds the 2 MB limit."})

        has_single_amount = bool(mapping.get("amount"))
        has_direction = bool(mapping.get("direction"))
        has_split_amounts = bool(mapping.get("debit_amount") and mapping.get("credit_amount"))
        if not mapping.get("date") or not (has_single_amount and has_direction or has_split_amounts):
            raise ValidationError({
                "mapping": "Map date and either amount + direction or both debit_amount + credit_amount columns."
            })

        try:
            sample = csv_text.lstrip("\ufeff")[:8192]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(
                io.StringIO(csv_text.lstrip("\ufeff")), dialect=dialect, restkey="__nexora_extra_columns__",
            )
            headers = reader.fieldnames or []
            if not headers:
                raise ValidationError({"csv_text": "CSV header row is missing."})

            column_keys = ("date", "amount", "direction", "debit_amount", "credit_amount",
                           "description", "reference", "external_id")
            mapped = [mapping[key] for key in column_keys if mapping.get(key)]
            unknown = [column for column in mapped if column not in headers]
            if unknown:
                raise ValidationError({"mapping": f"Mapped columns not found: {', '.join(unknown)}."})

            rows, errors = [], []
            debit_total = credit_total = 0
            for line_number, raw in enumerate(reader, start=2):
                extra_values = raw.pop("__nexora_extra_columns__", None)
                if not any(str(value or "").strip() for value in raw.values()) and not extra_values:
                    continue
                if len(rows) + len(errors) >= MAX_CSV_ROWS:
                    raise ValidationError({"csv_text": "CSV import is limited to 5,000 data rows."})
                if extra_values and any(str(value or "").strip() for value in extra_values):
                    errors.append({
                        "row": line_number,
                        "message": "Row contains more values than the CSV header defines.",
                    })
                    continue
                try:
                    if has_split_amounts:
                        debit = cls._parse_amount(
                            raw.get(mapping["debit_amount"]), mapping.get("decimal_separator", ""),
                            mapping.get("thousands_separator", ""), allow_zero=True, currency=currency,
                        )
                        credit = cls._parse_amount(
                            raw.get(mapping["credit_amount"]), mapping.get("decimal_separator", ""),
                            mapping.get("thousands_separator", ""), allow_zero=True, currency=currency,
                        )
                        if (debit > 0) == (credit > 0):
                            raise ValueError("Exactly one of debit or credit must contain a positive amount.")
                        direction, amount = ("expense", debit) if debit else ("income", credit)
                    else:
                        raw_direction = (raw.get(mapping["direction"]) or "").strip().casefold()
                        direction = cls.DIRECTION_MAP.get(raw_direction)
                        if direction is None:
                            raise ValueError(f"Unsupported direction value: {raw_direction or '(empty)'}")
                        amount = cls._parse_amount(
                            raw.get(mapping["amount"]),
                            decimal_separator=mapping.get("decimal_separator", ""),
                            thousands_separator=mapping.get("thousands_separator", ""), currency=currency,
                        )
                    debit_total += amount if direction == "expense" else 0
                    credit_total += amount if direction == "income" else 0
                    rows.append({
                        "transaction_date": cls._parse_date(
                            raw.get(mapping["date"]), mapping.get("date_format", "")
                        ).isoformat(),
                        "direction": direction,
                        "amount_minor": amount,
                        "currency": currency,
                        "description": (raw.get(mapping.get("description", "")) or "")[:500],
                        "reference": (raw.get(mapping.get("reference", "")) or "")[:150],
                        "external_id": (raw.get(mapping.get("external_id", "")) or "")[:150],
                    })
                except (ValueError, TypeError) as exc:
                    errors.append({"row": line_number, "message": str(exc)})

            if not rows and not errors:
                raise ValidationError({"csv_text": "CSV contains no data rows."})

            net_movement = credit_total - debit_total
            opening_balance = mapping.get("opening_balance", "").strip()
            closing_balance = mapping.get("closing_balance", "").strip()
            balance_check = None
            if opening_balance or closing_balance:
                if not opening_balance or not closing_balance:
                    raise ValidationError({
                        "mapping": "Provide both opening_balance and closing_balance to validate statement balance."
                    })
                opening = cls._parse_amount(
                    opening_balance, mapping.get("decimal_separator", ""),
                    mapping.get("thousands_separator", ""), allow_zero=True, currency=currency,
                )
                closing = cls._parse_amount(
                    closing_balance, mapping.get("decimal_separator", ""),
                    mapping.get("thousands_separator", ""), allow_zero=True, currency=currency,
                )
                expected = opening + net_movement
                balance_check = {
                    "opening_balance_minor": opening,
                    "closing_balance_minor": closing,
                    "expected_closing_balance_minor": expected,
                    "difference_minor": closing - expected,
                    "is_balanced": closing == expected,
                }

            return {
                "headers": headers,
                "currency": currency,
                "preview": rows[:20],
                "rows": rows,
                "row_count": len(rows) + len(errors),
                "valid_count": len(rows),
                "error_count": len(errors),
                "errors": errors[:100],
                "debit_total_minor": debit_total,
                "credit_total_minor": credit_total,
                "net_movement_minor": net_movement,
                "balance_check": balance_check,
                "can_import": bool(rows) and not errors and (balance_check is None or balance_check["is_balanced"]),
            }
        except csv.Error as exc:
            raise ValidationError({"csv_text": f"Unable to parse CSV: {exc}"}) from exc
