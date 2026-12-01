from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.serializers import FinanceTransactionSerializer
from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services.reversal_service import FinanceReversalService
from apps.identity.authentication import FirebaseIdentityAuthentication


class FinanceTransactionReversalAPIView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException("Authentication is required.").code, "Authentication is required.")
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException("Finance reversal access is denied.").code, "Finance reversal access is denied.")
        return super().handle_exception(exc)

    def post(self, request, account_id, transaction_id):
        account = FinanceAccount.objects.active().filter(pk=account_id).first()
        if account is None:
            raise NotFound("Finance account not found.")
        if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
            if account.owner_user_id != request.user.pk:
                raise PermissionDenied("Personal finance account access is denied.")
        else:
            decision = authorize(
                user=request.user,
                organization=account.organization,
                permission_code="finance.write",
            )
            if not decision.allowed:
                raise PermissionDenied("Business finance reversal access is denied.")

        original = FinanceTransaction.objects.active().filter(
            pk=transaction_id, account=account
        ).first()
        if original is None:
            raise NotFound("Transaction not found in this account.")

        key = request.headers.get("Idempotency-Key") or request.data.get("idempotency_key")
        if not key:
            raise ValidationError({"idempotency_key": "An Idempotency-Key header is required."})
        description = request.data.get("description", "")
        if not isinstance(description, str):
            raise ValidationError({"description": "Description must be text."})

        if original.metadata.get("transfer_type") == "internal":
            transfer_reference = original.metadata.get("transfer_reference")
            pair_owner = (
                {"owner_user": original.owner_user}
                if original.owner_user_id
                else {"organization": original.organization}
            )
            pair = FinanceTransaction.objects.active().filter(
                **pair_owner, metadata__transfer_reference=transfer_reference,
            ).select_related("account", "organization")
            for leg in pair:
                if leg.account_id is None:
                    raise NotFound("A transfer account could not be found.")
                if leg.account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
                    if leg.account.owner_user_id != request.user.pk:
                        raise PermissionDenied("Personal transfer account access is denied.")
                else:
                    decision = authorize(
                        user=request.user,
                        organization=leg.account.organization,
                        permission_code="finance.write",
                    )
                    if not decision.allowed:
                        raise PermissionDenied("Business transfer reversal access is denied.")
            result = FinanceReversalService.reverse_transfer(
                transaction_id=original.pk,
                actor=request.user,
                idempotency_key=str(key),
                description=description,
            )
            payload = {
                "reference": result["reference"],
                "outgoing": FinanceTransactionSerializer(result["outgoing"]).data,
                "incoming": FinanceTransactionSerializer(result["incoming"]).data,
            }
            return success_response(payload, status=201)

        reversal = FinanceReversalService.reverse_transaction(
            transaction_id=original.pk,
            idempotency_key=str(key),
            description=description,
        )
        return success_response(FinanceTransactionSerializer(reversal).data, status=201)
