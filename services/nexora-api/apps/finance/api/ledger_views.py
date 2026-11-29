from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.ledger_serializers import FinanceJournalEntrySerializer, FinanceLedgerAccountSerializer
from apps.finance.models import FinanceAccount, FinanceJournalEntry, FinanceLedgerAccount
from apps.identity.authentication import FirebaseIdentityAuthentication


class FinanceAccountLedgerAPIView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException("Authentication is required.").code, "Authentication is required.", status=401)
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException("Finance ledger access is denied.").code, "Finance ledger access is denied.", status=403)
        return super().handle_exception(exc)

    def get(self, request, account_id):
        account = FinanceAccount.objects.active().filter(
            pk=account_id,
            status=FinanceAccount.Status.ACTIVE,
        ).select_related("organization", "owner_user").first()
        if account is None:
            raise NotFound("Finance account not found.")
        if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
            if account.owner_user_id != request.user.pk:
                raise PermissionDenied("Personal finance ledger access is denied.")
        else:
            decision = authorize(
                user=request.user,
                organization=account.organization,
                permission_code="finance.read",
            )
            if not decision.allowed:
                raise PermissionDenied("Business finance ledger access is denied.")

        ledger_accounts = FinanceLedgerAccount.objects.active().filter(
            finance_account=account,
        ).order_by("account_type", "name")
        entries = FinanceJournalEntry.objects.active().filter(
            finance_account=account,
            status=FinanceJournalEntry.Status.POSTED,
        ).select_related("transaction").prefetch_related(
            "lines__ledger_account",
        ).order_by("-entry_date", "-created_at")
        return success_response({
            "accounts": FinanceLedgerAccountSerializer(ledger_accounts, many=True).data,
            "entries": FinanceJournalEntrySerializer(entries[:100], many=True).data,
        })
