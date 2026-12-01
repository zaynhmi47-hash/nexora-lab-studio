from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from django.db.models import Q, Sum, Value, BigIntegerField
from django.db.models.functions import Coalesce
from rest_framework.views import APIView

from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.ledger_serializers import FinanceJournalEntrySerializer, FinanceLedgerAccountSerializer
from apps.finance.models import FinanceAccount, FinanceJournalEntry, FinanceJournalLine, FinanceLedgerAccount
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

    def _account(self, request, account_id):
        account = FinanceAccount.objects.active().filter(pk=account_id, status=FinanceAccount.Status.ACTIVE).first()
        if account is None:
            raise NotFound("Finance account not found.")
        if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
            if account.owner_user_id != request.user.pk:
                raise PermissionDenied("Personal finance ledger access is denied.")
        else:
            decision = authorize(user=request.user, organization=account.organization, permission_code="finance.read")
            if not decision.allowed:
                raise PermissionDenied("Business finance ledger access is denied.")
        return account

    def get(self, request, account_id):
        account = self._account(request, account_id)
        records = FinanceLedgerAccount.objects.active().filter(account=account, is_active=True).annotate(
            debit_total_minor=Coalesce(
                Sum("journal_lines__debit_minor", filter=Q(journal_lines__entry__status=FinanceJournalEntry.Status.POSTED)),
                Value(0), output_field=BigIntegerField(),
            ),
            credit_total_minor=Coalesce(
                Sum("journal_lines__credit_minor", filter=Q(journal_lines__entry__status=FinanceJournalEntry.Status.POSTED)),
                Value(0), output_field=BigIntegerField(),
            ),
        )
        return success_response(FinanceLedgerAccountSerializer(records, many=True).data)


class FinanceAccountJournalAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        records = (
            FinanceJournalEntry.objects.active()
            .filter(transaction__account=account, status=FinanceJournalEntry.Status.POSTED)
            .prefetch_related("lines__ledger_account")
            .order_by("-posted_at", "-created_at")
        )
        return success_response(FinanceJournalEntrySerializer(records, many=True).data)



class FinanceAccountTrialBalanceAPIView(FinanceAccountLedgerAPIView):
    def get(self, request, account_id):
        account = self._account(request, account_id)
        totals = FinanceJournalLine.objects.filter(
            entry__transaction__account=account,
            entry__status=FinanceJournalEntry.Status.POSTED,
        ).aggregate(
            debit_total_minor=Coalesce(Sum("debit_minor"), Value(0), output_field=BigIntegerField()),
            credit_total_minor=Coalesce(Sum("credit_minor"), Value(0), output_field=BigIntegerField()),
        )
        totals["is_balanced"] = totals["debit_total_minor"] == totals["credit_total_minor"]
        totals["currency"] = account.currency
        return success_response(totals)
