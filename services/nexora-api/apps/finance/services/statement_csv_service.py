import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.utils import timezone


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
    def _parse_amount(value, decimal_separator="", thousands_separator=""):
        raw = (value or "").strip().replace(" ", "")
        if not raw:
            raise ValueError("Amount is empty.")
        negative = raw.startswith("(") and raw.endswith(")")
        raw = raw.strip("()")
        if decimal_separator:
            if thousands_separator:
                raw = raw.replace(thousands_separator, "")
            if decimal_separator != ".":
                raw = raw.replace(decimal_separator, ".")
        else:
            comma, dot = raw.rfind(","), raw.rfind(".")
            if comma >= 0 and dot >= 0:
                decimal = "," if comma > dot else "."
                raw = raw.replace("." if decimal == "," else ",", "").replace(decimal, ".")
            elif comma >= 0:
                tail = raw.rsplit(",", 1)[-1]
                raw = raw.replace(",", "." if len(tail) in (1, 2) else "")
            elif dot >= 0:
                tail = raw.rsplit(".", 1)[-1]
                if len(tail) not in (1, 2):
                    raw = raw.replace(".", "")
        try:
            amount = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError("Amount is not a valid number.") from exc
        if negative:
            amount = -amount
        if amount <= 0:
            raise ValueError("Amount must be greater than zero; direction is mapped separately.")
        if amount != amount.to_integral_value():
            raise ValueError("IDR amounts must be whole rupiah values.")
        return int(amount)

    @classmethod
    def preview(cls, *, csv_text, mapping):
        if not isinstance(csv_text, str) or not csv_text.strip():
            raise ValidationError({"csv_text": "CSV content is required."})
        if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
            raise ValidationError({"csv_text": "CSV content exceeds the 2 MB limit."})
        required = ("date", "amount", "direction")
        missing = [key for key in required if not mapping.get(key)]
        if missing:
            raise ValidationError({"mapping": f"Column mapping required for: {', '.join(missing)}."})
        try:
            sample = csv_text.lstrip("\ufeff")[:8192]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")), dialect=dialect)
            headers = reader.fieldnames or []
            if not headers:
                raise ValidationError({"csv_text": "CSV header row is missing."})
            column_keys = ("date", "amount", "direction", "description", "reference", "external_id")
            mapped = [mapping[key] for key in column_keys if mapping.get(key)]
            unknown = [column for column in mapped if column not in headers]
            if unknown:
                raise ValidationError({"mapping": f"Mapped columns not found: {', '.join(unknown)}."})
            rows, errors = [], []
            for line_number, raw in enumerate(reader, start=2):
                if not any((value or "").strip() for value in raw.values()):
                    continue
                if len(rows) + len(errors) >= MAX_CSV_ROWS:
                    raise ValidationError({"csv_text": "CSV import is limited to 5,000 data rows."})
                try:
                    raw_direction = (raw.get(mapping["direction"]) or "").strip().casefold()
                    direction = cls.DIRECTION_MAP.get(raw_direction)
                    if direction is None:
                        raise ValueError(f"Unsupported direction value: {raw_direction or '(empty)'}")
                    amount = cls._parse_amount(
                        raw.get(mapping["amount"]),
                        decimal_separator=mapping.get("decimal_separator", ""),
                        thousands_separator=mapping.get("thousands_separator", ""),
                    )
                    row = {
                        "transaction_date": cls._parse_date(raw.get(mapping["date"]), mapping.get("date_format", "")).isoformat(),
                        "direction": direction,
                        "amount_minor": amount,
                        "currency": "IDR",
                        "description": (raw.get(mapping.get("description", "")) or "")[:500],
                        "reference": (raw.get(mapping.get("reference", "")) or "")[:150],
                        "external_id": (raw.get(mapping.get("external_id", "")) or "")[:150],
                    }
                    rows.append(row)
                except (ValueError, TypeError) as exc:
                    errors.append({"row": line_number, "message": str(exc)})
            if not rows and not errors:
                raise ValidationError({"csv_text": "CSV contains no data rows."})
            return {
                "headers": headers,
                "preview": rows[:20],
                "rows": rows,
                "row_count": len(rows) + len(errors),
                "valid_count": len(rows),
                "error_count": len(errors),
                "errors": errors[:100],
                "can_import": bool(rows) and not errors,
            }
        except csv.Error as exc:
            raise ValidationError({"csv_text": f"Unable to parse CSV: {exc}"}) from exc
