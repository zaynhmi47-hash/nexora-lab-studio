from datetime import date

from django.utils.dateparse import parse_date
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.models import FinanceAccount
from apps.finance.services.ledger_reporting_service import FinanceLedgerReportingService
from apps.identity.authentication import FirebaseIdentityAuthentication


class FinanceAccountLedgerReportsAPIView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException("Authentication is required.").code, "Authentication is required.", status=401)
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException("Finance report access is denied.").code, "Finance report access is denied.", status=403)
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
                raise PermissionDenied("Personal finance report access is denied.")
        else:
            decision = authorize(
                user=request.user,
                organization=account.organization,
                permission_code="finance.read",
            )
            if not decision.allowed:
                raise PermissionDenied("Business finance report access is denied.")

        start_value = request.query_params.get("start_date")
        end_value = request.query_params.get("end_date")
        start_date = parse_date(start_value or "")
        end_date = parse_date(end_value or "")
        if start_date is None or end_date is None:
            raise ValidationError({"date_range": "Provide valid start_date and end_date values in YYYY-MM-DD format."})
        if start_date > end_date:
            raise ValidationError({"date_range": "start_date must be on or before end_date."})
        if (end_date - start_date).days > 366:
            raise ValidationError({"date_range": "A report period cannot exceed 367 calendar days."})

        report = FinanceLedgerReportingService.build_reports(
            finance_account=account,
            start_date=start_date,
            end_date=end_date,
        )
        return success_response(report)
