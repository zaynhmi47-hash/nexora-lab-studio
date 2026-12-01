from rest_framework import serializers, status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.serializers import FinanceTransactionSerializer
from apps.finance.models import FinanceAccount
from apps.finance.services.transfer_service import FinanceTransferService
from apps.identity.authentication import FirebaseIdentityAuthentication


class FinanceTransferAPIView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException("Authentication is required.").code, "Authentication is required.")
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException("Finance transfer access is denied.").code, "Finance transfer access is denied.")
        return super().handle_exception(exc)

    def post(self, request):
        data = request.data
        source_id = data.get("source_account_id")
        destination_id = data.get("destination_account_id")
        amount = data.get("amount_minor")
        occurred_at = data.get("occurred_at")
        key = request.headers.get("Idempotency-Key") or data.get("idempotency_key")
        description = data.get("description", "")
        occurred_at = serializers.DateTimeField().run_validation(occurred_at) if occurred_at else None
        if not source_id or not destination_id or not occurred_at or not key:
            raise ValidationError("source_account_id, destination_account_id, occurred_at and idempotency_key are required.")
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            raise ValidationError({"amount_minor": "A positive integer amount is required."})
        if isinstance(data.get("amount_minor"), bool) or amount <= 0:
            raise ValidationError({"amount_minor": "A positive integer amount is required."})

        accounts = FinanceAccount.objects.active().filter(
            pk__in=[source_id, destination_id], status=FinanceAccount.Status.ACTIVE
        ).select_related("organization")
        by_id = {str(account.pk): account for account in accounts}
        source, destination = by_id.get(str(source_id)), by_id.get(str(destination_id))
        if source is None or destination is None:
            raise NotFound("Both active finance accounts must exist.")
        for account in (source, destination):
            if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
                if account.owner_user_id != request.user.pk:
                    raise PermissionDenied("Personal finance account access is denied.")
            else:
                decision = authorize(
                    user=request.user, organization=account.organization,
                    permission_code="finance.write",
                )
                if not decision.allowed:
                    raise PermissionDenied("Business finance transfer access is denied.")

        result = FinanceTransferService.create_transfer(
            source_account_id=source.pk,
            destination_account_id=destination.pk,
            actor=request.user,
            amount_minor=amount,
            occurred_at=occurred_at,
            idempotency_key=str(key),
            description=str(description)[:500],
        )
        payload = {
            "reference": result["reference"],
            "outgoing": FinanceTransactionSerializer(result["outgoing"]).data,
            "incoming": FinanceTransactionSerializer(result["incoming"]).data,
        }
        return success_response(payload, status=status.HTTP_201_CREATED)
