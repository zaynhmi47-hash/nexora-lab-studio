import hashlib
import json
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.finance.models import (
    FinanceAccount,
    FinanceReconciliationEvent,
    FinanceStatementImport,
    FinanceStatementLine,
    FinanceTransaction,
)


class FinanceReconciliationService:
    @staticmethod
    def _same_statement_fingerprint(*, account, row, exclude_id=None):
        external_id = (row.get("external_id") or "").strip()
        if external_id:
            existing_external = FinanceStatementLine.objects.filter(
                account=account, external_id=external_id,
            ).exclude(
                status=FinanceStatementLine.Status.DUPLICATE,
            ).exclude(
                statement_import__status=FinanceStatementImport.Status.CANCELLED,
            ).order_by("created_at").first()
            if existing_external:
                existing_identity = (
                    existing_external.transaction_date,
                    existing_external.direction,
                    existing_external.amount_minor,
                    existing_external.currency,
                )
                incoming_identity = (
                    row["transaction_date"],
                    row["direction"],
                    row["amount_minor"],
                    row.get("currency", account.currency),
                )
                if existing_identity != incoming_identity:
                    raise ValidationError({
                        "external_id": (
                            "A statement external ID already exists with different transaction details."
                        )
                    })
                return existing_external
        candidates = FinanceStatementLine.objects.filter(
            account=account,
            amount_minor=row["amount_minor"],
            direction=row["direction"],
            currency=row.get("currency", account.currency),
            transaction_date__date=row["transaction_date"].date(),
        ).exclude(
            status=FinanceStatementLine.Status.DUPLICATE,
        ).exclude(
            statement_import__status=FinanceStatementImport.Status.CANCELLED,
        )
        if exclude_id:
            candidates = candidates.exclude(pk=exclude_id)
        reference = (row.get("reference") or "").strip().casefold()
        for candidate in candidates.order_by("created_at"):
            candidate_reference = (candidate.reference or "").strip().casefold()
            if reference and candidate_reference == reference:
                return candidate
            if not reference and not candidate_reference:
                left = (row.get("description") or "").strip().casefold()
                right = (candidate.description or "").strip().casefold()
                if left and left == right:
                    return candidate
        return None

    @classmethod
    @transaction.atomic
    def import_statement(cls, *, account, source_name, lines, actor=None, external_account_ref="",
                         statement_start=None, statement_end=None, idempotency_key=""):
        if not lines:
            raise ValidationError("At least one statement line is required.")
        if len(lines) > 5000:
            raise ValidationError("A single import is limited to 5,000 statement lines.")

        # Serialize imports for the same account so retries cannot create a
        # second batch while the first request is being committed.
        locked_account = FinanceAccount.objects.select_for_update().get(pk=account.pk)
        normalized_rows = []
        for row in lines:
            transaction_date = row["transaction_date"]
            if isinstance(transaction_date, str):
                try:
                    transaction_date = datetime.fromisoformat(transaction_date.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValidationError({"transaction_date": "Statement transaction date must be a valid ISO-8601 datetime."}) from exc
            normalized_rows.append({
                "external_id": (row.get("external_id") or "").strip(),
                "transaction_date": transaction_date,
                "direction": row["direction"],
                "amount_minor": row["amount_minor"],
                "currency": row.get("currency", locked_account.currency),
                "description": row.get("description", ""),
                "reference": row.get("reference", ""),
            })

        normalized_fingerprint_payload = {
            "source_name": source_name,
            "external_account_ref": external_account_ref,
            "statement_start": statement_start.isoformat() if statement_start else None,
            "statement_end": statement_end.isoformat() if statement_end else None,
            "lines": [
                {
                    key: (value.isoformat() if isinstance(value, datetime) else value)
                    for key, value in row.items()
                }
                for row in normalized_rows
            ],
        }
        request_fingerprint = hashlib.sha256(
            json.dumps(normalized_fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        idempotency_key = (idempotency_key or "").strip()
        if idempotency_key:
            if len(idempotency_key) > 128:
                raise ValidationError({"idempotency_key": "Idempotency key must be 128 characters or fewer."})
            existing_keyed_batch = FinanceStatementImport.objects.select_for_update().filter(
                account=locked_account,
                idempotency_key=idempotency_key,
            ).first()
            if existing_keyed_batch:
                if existing_keyed_batch.request_fingerprint != request_fingerprint:
                    raise ValidationError({
                        "idempotency_key": "This idempotency key was already used with a different statement payload."
                    })
                return {
                    "batch": existing_keyed_batch,
                    "imported_count": existing_keyed_batch.imported_count,
                    "duplicate_count": existing_keyed_batch.lines.filter(
                        status=FinanceStatementLine.Status.DUPLICATE,
                    ).count(),
                    "replayed": True,
                }

        candidates = FinanceStatementImport.objects.select_for_update().filter(
            account=locked_account,
            source_name=source_name,
            external_account_ref=external_account_ref,
            statement_start=statement_start,
            statement_end=statement_end,
            imported_count=len(normalized_rows),
        ).exclude(status=FinanceStatementImport.Status.CANCELLED).order_by("-created_at")
        keys = ("external_id", "transaction_date", "direction", "amount_minor", "currency", "description", "reference")
        expected = [tuple(row[key] for key in keys) for row in normalized_rows]
        for existing_batch in candidates:
            actual = [
                tuple(getattr(line, key) for key in keys)
                for line in existing_batch.lines.order_by("created_at")
            ]
            if actual == expected:
                if idempotency_key and not existing_batch.idempotency_key:
                    existing_batch.idempotency_key = idempotency_key
                    existing_batch.request_fingerprint = request_fingerprint
                    existing_batch.save(update_fields=["idempotency_key", "request_fingerprint", "updated_at"])
                return {
                    "batch": existing_batch,
                    "imported_count": existing_batch.imported_count,
                    "duplicate_count": existing_batch.lines.filter(
                        status=FinanceStatementLine.Status.DUPLICATE,
                    ).count(),
                    "replayed": True,
                }

        batch = FinanceStatementImport.objects.create(
            account=locked_account,
            source_name=source_name,
            external_account_ref=external_account_ref,
            statement_start=statement_start,
            statement_end=statement_end,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        imported = 0
        duplicates = 0
        for values in normalized_rows:
            duplicate = cls._same_statement_fingerprint(account=locked_account, row=values)
            line = FinanceStatementLine.objects.create(
                account=locked_account,
                statement_import=batch,
                **values,
                status=FinanceStatementLine.Status.DUPLICATE if duplicate else FinanceStatementLine.Status.PENDING,
                duplicate_of=duplicate,
            )
            event_type = (
                FinanceReconciliationEvent.EventType.DUPLICATE_DETECTED
                if duplicate else FinanceReconciliationEvent.EventType.IMPORTED
            )
            FinanceReconciliationEvent.objects.create(
                statement_line=line,
                event_type=event_type,
                actor=actor,
                details={"source_name": source_name, "duplicate_of": str(duplicate.pk) if duplicate else None},
            )
            imported += 1
            duplicates += int(duplicate is not None)
        batch.imported_count = imported
        batch.status = (
            FinanceStatementImport.Status.RECONCILING
            if batch.lines.filter(status=FinanceStatementLine.Status.PENDING).exists()
            else FinanceStatementImport.Status.COMPLETED
        )
        batch.save(update_fields=["imported_count", "status", "updated_at"])
        return {"batch": batch, "imported_count": imported, "duplicate_count": duplicates, "replayed": False}

    @classmethod
    @transaction.atomic
    def cancel_import_batch(cls, *, account, batch_id, actor, reason):
        if not reason or not reason.strip():
            raise ValidationError({"reason": "A cancellation reason is required."})
        batch = FinanceStatementImport.objects.select_for_update().filter(
            pk=batch_id, account=account,
        ).first()
        if batch is None:
            raise ValidationError("Statement import batch was not found in this finance account.")
        if batch.status == FinanceStatementImport.Status.CANCELLED:
            return {"batch": batch, "cancelled_count": 0, "already_cancelled": True}
        if batch.status not in (
            FinanceStatementImport.Status.IMPORTED,
            FinanceStatementImport.Status.RECONCILING,
        ):
            raise ValidationError("Only imported or reconciling batches can be cancelled.")
        lines = list(batch.lines.select_for_update().order_by("created_at"))
        if any(line.status == FinanceStatementLine.Status.MATCHED for line in lines):
            raise ValidationError("A batch containing reconciled statement lines cannot be cancelled.")
        cancelled_count = 0
        for line in lines:
            if line.status != FinanceStatementLine.Status.IGNORED:
                line.status = FinanceStatementLine.Status.IGNORED
                line.save(update_fields=["status", "updated_at"])
                cancelled_count += 1
            FinanceReconciliationEvent.objects.create(
                statement_line=line,
                event_type=FinanceReconciliationEvent.EventType.BATCH_CANCELLED,
                actor=actor,
                details={
                    "batch_id": str(batch.pk),
                    "reason": reason.strip(),
                },
            )
        batch.status = FinanceStatementImport.Status.CANCELLED
        batch.save(update_fields=["status", "updated_at"])
        return {"batch": batch, "cancelled_count": cancelled_count, "already_cancelled": False}

    @staticmethod
    def _candidate_transactions(*, line):
        start = line.transaction_date - timedelta(days=1)
        end = line.transaction_date + timedelta(days=1)
        candidates = FinanceTransaction.objects.select_for_update().active().filter(
            account=line.account,
            status=FinanceTransaction.Status.POSTED,
            direction=line.direction,
            amount_minor=line.amount_minor,
            currency=line.currency,
            occurred_at__gte=start,
            occurred_at__lte=end,
            reversal__isnull=True,
            reversal_of__isnull=True,
        ).exclude(reconciled_statement_line__isnull=False)
        if line.reference:
            candidates = candidates.filter(reference__iexact=line.reference)
        return candidates.order_by("occurred_at")

    @classmethod
    @transaction.atomic
    def auto_match(cls, *, account, actor=None):
        lines = FinanceStatementLine.objects.select_for_update().filter(
            account=account, status=FinanceStatementLine.Status.PENDING,
        ).select_related("account", "statement_import").order_by("transaction_date", "created_at")
        batch_ids = list(FinanceStatementImport.objects.filter(
            account=account,
            status__in=(FinanceStatementImport.Status.IMPORTED, FinanceStatementImport.Status.RECONCILING),
        ).values_list("pk", flat=True))
        counts = {"matched": 0, "unmatched": 0, "ambiguous": 0, "duplicates": 0}
        for line in lines:
            candidates = list(cls._candidate_transactions(line=line)[:2])
            if not candidates:
                counts["unmatched"] += 1
                continue
            if len(candidates) > 1:
                counts["ambiguous"] += 1
                continue
            record = candidates[0]
            line.status = FinanceStatementLine.Status.MATCHED
            line.matched_transaction = record
            line.match_method = FinanceStatementLine.MatchMethod.AUTOMATIC
            line.matched_at = timezone.now()
            line.matched_by = actor
            line.save()
            FinanceReconciliationEvent.objects.create(
                statement_line=line,
                event_type=FinanceReconciliationEvent.EventType.AUTO_MATCHED,
                transaction=record,
                actor=actor,
                details={"rule": "same_account_direction_amount_currency_and_date_within_one_day",
                         "reference_required": bool(line.reference)},
            )
            counts["matched"] += 1
        for batch in FinanceStatementImport.objects.filter(pk__in=batch_ids):
            pending = batch.lines.filter(status=FinanceStatementLine.Status.PENDING).exists()
            batch.status = FinanceStatementImport.Status.RECONCILING if pending else FinanceStatementImport.Status.COMPLETED
            batch.save(update_fields=["status", "updated_at"])
        counts["duplicates"] = FinanceStatementLine.objects.filter(
            account=account,
            status=FinanceStatementLine.Status.DUPLICATE,
        ).count()
        return counts

    @classmethod
    @transaction.atomic
    def manual_match(cls, *, account, statement_line_id, transaction_id, actor, reason):
        if not reason or not reason.strip():
            raise ValidationError({"reason": "A reason is required for manual reconciliation."})
        line = FinanceStatementLine.objects.select_for_update().filter(
            pk=statement_line_id, account=account,
        ).first()
        if line is None:
            raise ValidationError("Statement line was not found in this finance account.")
        if line.status != FinanceStatementLine.Status.PENDING:
            raise ValidationError("Only pending statement lines can be manually matched.")
        record = FinanceTransaction.objects.select_for_update().filter(
            pk=transaction_id, account=account, status=FinanceTransaction.Status.POSTED,
        ).first()
        if record is None:
            raise ValidationError("Posted transaction was not found in this finance account.")
        if (record.direction, record.amount_minor, record.currency) != (
            line.direction, line.amount_minor, line.currency,
        ):
            raise ValidationError("Statement and internal transaction amount, direction, and currency must match.")
        if FinanceStatementLine.objects.filter(matched_transaction=record).exists():
            raise ValidationError("This internal transaction has already been reconciled.")
        line.status = FinanceStatementLine.Status.MATCHED
        line.matched_transaction = record
        line.match_method = FinanceStatementLine.MatchMethod.MANUAL
        line.matched_at = timezone.now()
        line.matched_by = actor
        line.save()
        FinanceReconciliationEvent.objects.create(
            statement_line=line,
            event_type=FinanceReconciliationEvent.EventType.MANUALLY_MATCHED,
            transaction=record,
            actor=actor,
            details={"reason": reason.strip()},
        )
        return line
