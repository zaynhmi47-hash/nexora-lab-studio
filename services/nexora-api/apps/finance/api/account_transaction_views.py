from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.serializers import FinanceTransactionListQuerySerializer, FinanceTransactionSerializer
from apps.finance.models import FinanceAccount, FinanceTransaction
from apps.finance.services import FinanceTransactionService
from apps.identity.authentication import FirebaseIdentityAuthentication


class FinanceAccountTransactionAPIView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException("Authentication is required.").code, "Authentication is required.")
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException("Finance transaction access is denied.").code, "Finance transaction access is denied.")
        return super().handle_exception(exc)

    def _get_account(self, request, account_id, *, write=False):
        account = FinanceAccount.objects.active().filter(pk=account_id, status=FinanceAccount.Status.ACTIVE).first()
        if account is None:
            raise NotFound("Finance account not found.")
        if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL:
            if account.owner_user_id != request.user.pk:
                raise PermissionDenied("Personal finance account access is denied.")
        else:
            decision = authorize(
                user=request.user,
                organization=account.organization,
                permission_code="finance.write" if write else "finance.read",
            )
            if not decision.allowed:
                raise PermissionDenied("Business finance account access is denied.")
        return account

    def get(self, request, account_id):
        account = self._get_account(request, account_id)
        query = FinanceTransactionListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        records = FinanceTransaction.objects.active().filter(account=account).prefetch_related("reversal")
        filters = query.validated_data
        if filters.get("direction"):
            records = records.filter(direction=filters["direction"])
        if filters.get("status"):
            records = records.filter(status=filters["status"])
        if filters.get("start_date"):
            records = records.filter(occurred_at__date__gte=filters["start_date"])
        if filters.get("end_date"):
            records = records.filter(occurred_at__date__lte=filters["end_date"])
        return success_response(FinanceTransactionSerializer(records, many=True).data)

    def post(self, request, account_id):
        account = self._get_account(request, account_id, write=True)
        serializer = FinanceTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        data.setdefault("currency", account.currency)
        owner = (
            {"owner_user": request.user}
            if account.ownership_type == FinanceAccount.OwnershipType.PERSONAL
            else {"organization": account.organization}
        )
        record = FinanceTransactionService.create_transaction(
            **owner, account=account, **data,
        )
        return success_response(FinanceTransactionSerializer(record).data, status=201)
