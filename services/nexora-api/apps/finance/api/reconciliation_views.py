from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.access.services import authorize
from apps.core.api.response import success_response
from apps.finance.api.ledger_views import FinanceAccountLedgerAPIView
from apps.finance.models import FinanceReconciliationEvent, FinanceStatementImport, FinanceStatementLine, FinanceTransaction
from apps.finance.services.reconciliation_service import FinanceReconciliationService
from apps.finance.services.statement_csv_service import FinanceStatementCSVService
from apps.finance.services.statement_ofx_service import FinanceStatementOFXService


class FinanceStatementLineInputSerializer(serializers.Serializer):
    external_id = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    transaction_date = serializers.DateTimeField()
    direction = serializers.ChoiceField(choices=("income", "expense"))
    amount_minor = serializers.IntegerField(min_value=1)
    currency = serializers.CharField(max_length=3, default="IDR")
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    reference = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")

    def validate_currency(self, value):
        if value != "IDR":
            raise serializers.ValidationError("Only IDR is supported by the initial finance domain contract.")
        return value


class FinanceStatementImportInputSerializer(serializers.Serializer):
    source_name = serializers.CharField(max_length=120)
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    external_account_ref = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    statement_start = serializers.DateField(required=False, allow_null=True)
    statement_end = serializers.DateField(required=False, allow_null=True)
    lines = FinanceStatementLineInputSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        if len(attrs["lines"]) > 5000:
            raise serializers.ValidationError({"lines": "A single import is limited to 5,000 rows."})
        if attrs.get("statement_start") and attrs.get("statement_end") and attrs["statement_end"] < attrs["statement_start"]:
            raise serializers.ValidationError({"statement_end": "Statement end must be on or after its start."})
        return attrs


class FinanceStatementLineSerializer(serializers.ModelSerializer):
    statement_import_id = serializers.UUIDField(read_only=True)
    matched_transaction_id = serializers.UUIDField(read_only=True)
    duplicate_of_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = FinanceStatementLine
        fields = (
            "id", "statement_import_id", "external_id", "transaction_date", "direction",
            "amount_minor", "currency", "description", "reference", "status",
            "matched_transaction_id", "duplicate_of_id", "match_method", "matched_at",
        )
        read_only_fields = fields


class FinanceStatementImportSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinanceStatementImport
        fields = (
            "id", "source_name", "external_account_ref", "statement_start",
            "statement_end", "status", "imported_count", "created_at",
        )
        read_only_fields = fields


class FinanceReconciliationEventSerializer(serializers.ModelSerializer):
    transaction_id = serializers.UUIDField(read_only=True)
    actor_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = FinanceReconciliationEvent
        fields = ("id", "event_type", "transaction_id", "actor_id", "details", "created_at")
        read_only_fields = fields


class FinanceManualMatchInputSerializer(serializers.Serializer):
    transaction_id = serializers.UUIDField()
    reason = serializers.CharField(min_length=3, max_length=500)


class FinanceStatementCSVPreviewInputSerializer(serializers.Serializer):
    csv_text = serializers.CharField(max_length=2 * 1024 * 1024)
    mapping = serializers.DictField(child=serializers.CharField(allow_blank=True), allow_empty=False)


class FinanceStatementCSVPreviewAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id):
        FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceStatementCSVPreviewInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            result = FinanceStatementCSVService.preview(**payload.validated_data)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        result.pop("rows", None)
        return success_response(result)


class FinanceStatementCSVImportInputSerializer(FinanceStatementCSVPreviewInputSerializer):
    source_name = serializers.CharField(max_length=120)
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    external_account_ref = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    statement_start = serializers.DateField(required=False, allow_null=True)
    statement_end = serializers.DateField(required=False, allow_null=True)


class FinanceStatementCSVImportAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id):
        account = FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceStatementCSVImportInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        try:
            parsed = FinanceStatementCSVService.preview(csv_text=values["csv_text"], mapping=values["mapping"])
            if not parsed["can_import"]:
                raise serializers.ValidationError({
                    "csv_rows": "Correct all invalid rows before importing.",
                    "errors": parsed["errors"],
                })
            result = FinanceReconciliationService.import_statement(
                account=account,
                actor=request.user,
                source_name=values["source_name"],
                external_account_ref=values["external_account_ref"],
                statement_start=values.get("statement_start"),
                statement_end=values.get("statement_end"),
                idempotency_key=values["idempotency_key"],
                lines=parsed["rows"],
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        return success_response({
            "import": FinanceStatementImportSerializer(result["batch"]).data,
            "imported_count": result["imported_count"],
            "duplicate_count": result["duplicate_count"],
            "replayed": result.get("replayed", False),
        }, status=201)


class FinanceStatementOFXPreviewInputSerializer(serializers.Serializer):
    ofx_text = serializers.CharField(max_length=2 * 1024 * 1024)


class FinanceStatementOFXImportInputSerializer(FinanceStatementOFXPreviewInputSerializer):
    source_name = serializers.CharField(max_length=120)
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    external_account_ref = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    statement_start = serializers.DateField(required=False, allow_null=True)
    statement_end = serializers.DateField(required=False, allow_null=True)


class FinanceStatementOFXPreviewAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id):
        FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceStatementOFXPreviewInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            result = FinanceStatementOFXService.preview(**payload.validated_data)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        result.pop("rows", None)
        return success_response(result)


class FinanceStatementOFXImportAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id):
        account = FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceStatementOFXImportInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        try:
            parsed = FinanceStatementOFXService.preview(ofx_text=values["ofx_text"])
            if not parsed["can_import"]:
                raise serializers.ValidationError({
                    "ofx_transactions": "Correct all invalid OFX transactions before importing.",
                    "errors": parsed["errors"],
                })
            result = FinanceReconciliationService.import_statement(
                account=account,
                actor=request.user,
                source_name=values["source_name"],
                external_account_ref=values["external_account_ref"],
                statement_start=values.get("statement_start"),
                statement_end=values.get("statement_end"),
                idempotency_key=values["idempotency_key"],
                lines=parsed["rows"],
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        return success_response({
            "import": FinanceStatementImportSerializer(result["batch"]).data,
            "imported_count": result["imported_count"],
            "duplicate_count": result["duplicate_count"],
            "replayed": result.get("replayed", False),
        }, status=201)


class FinanceReconciliationAPIView(FinanceAccountLedgerAPIView):
    def _write_account(self, request, account_id):
        account = self._account(request, account_id)
        if account.ownership_type == "business":
            decision = authorize(
                user=request.user, organization=account.organization, permission_code="finance.write",
            )
            if not decision.allowed:
                raise PermissionDenied("Business finance reconciliation write access is denied.")
        return account

    def get(self, request, account_id):
        account = self._account(request, account_id)
        batches = FinanceStatementImport.objects.active().filter(account=account).order_by("-created_at")[:50]
        lines = FinanceStatementLine.objects.active().filter(account=account).select_related("matched_transaction").order_by("-transaction_date", "-created_at")
        candidates = FinanceTransaction.objects.active().filter(
            account=account,
            status=FinanceTransaction.Status.POSTED,
            reversal_of__isnull=True,
            reversal__isnull=True,
        ).exclude(reconciled_statement_line__isnull=False).order_by("-occurred_at")[:100]
        status = request.query_params.get("status")
        if status:
            if status not in FinanceStatementLine.Status.values:
                raise serializers.ValidationError({"status": "Unsupported statement line status."})
            lines = lines.filter(status=status)
        lines = lines[:500]
        return success_response({
            "imports": FinanceStatementImportSerializer(batches, many=True).data,
            "lines": FinanceStatementLineSerializer(lines, many=True).data,
            "candidate_transactions": [{
                "id": str(item.pk),
                "occurred_at": item.occurred_at.isoformat(),
                "direction": item.direction,
                "amount_minor": item.amount_minor,
                "currency": item.currency,
                "description": item.description,
                "reference": item.reference,
            } for item in candidates],
        })

    def post(self, request, account_id):
        account = self._write_account(request, account_id)
        serializer = FinanceStatementImportInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            result = FinanceReconciliationService.import_statement(
                account=account,
                actor=request.user,
                **values,
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, 'message_dict', exc.messages)) from exc
        return success_response({
            "import": FinanceStatementImportSerializer(result["batch"]).data,
            "imported_count": result["imported_count"],
            "duplicate_count": result["duplicate_count"],
            "replayed": result.get("replayed", False),
        }, status=201)


class FinanceStatementImportCancelInputSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=500)


class FinanceStatementImportCancelAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id, import_id):
        account = FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceStatementImportCancelInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            result = FinanceReconciliationService.cancel_import_batch(
                account=account,
                batch_id=import_id,
                actor=request.user,
                reason=payload.validated_data["reason"],
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        return success_response({
            "import": FinanceStatementImportSerializer(result["batch"]).data,
            "cancelled_count": result["cancelled_count"],
            "already_cancelled": result["already_cancelled"],
        })


class FinanceAutoReconcileAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id):
        account = FinanceReconciliationAPIView()._write_account(request, account_id)
        try:
            result = FinanceReconciliationService.auto_match(account=account, actor=request.user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, 'message_dict', exc.messages)) from exc
        return success_response(result)


class FinanceManualReconcileAPIView(FinanceAccountLedgerAPIView):
    def post(self, request, account_id, statement_line_id):
        account = FinanceReconciliationAPIView()._write_account(request, account_id)
        payload = FinanceManualMatchInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            line = FinanceReconciliationService.manual_match(
                account=account,
                statement_line_id=statement_line_id,
                transaction_id=payload.validated_data["transaction_id"],
                actor=request.user,
                reason=payload.validated_data["reason"],
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, 'message_dict', exc.messages)) from exc
        return success_response(FinanceStatementLineSerializer(line).data)


class FinanceReconciliationEventsAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id, statement_line_id):
        account = self._account(request, account_id)
        if not FinanceStatementLine.objects.active().filter(pk=statement_line_id, account=account).exists():
            raise NotFound("Statement line not found.")
        events = FinanceReconciliationEvent.objects.active().filter(
            statement_line_id=statement_line_id,
        ).order_by("created_at")
        return success_response(FinanceReconciliationEventSerializer(events, many=True).data)
