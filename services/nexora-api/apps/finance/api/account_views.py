from django.db.models import Q
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from apps.access.services import authorize
from apps.core.api.response import error_response, success_response
from apps.core.exceptions import AuthenticationException, PermissionDeniedException
from apps.finance.api.account_serializers import FinanceAccountCreateSerializer, FinanceAccountSerializer
from apps.finance.models import FinanceAccount
from apps.identity.authentication import FirebaseIdentityAuthentication
from apps.organizations.models import Membership
from apps.organizations.selectors import get_active_membership

class FinanceAccountListCreateView(APIView):
    authentication_classes: list[type[BaseAuthentication]] = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]
    def handle_exception(self, exc):
        if isinstance(exc, NotAuthenticated):
            return error_response(AuthenticationException().code, "Authentication is required.")
        if isinstance(exc, PermissionDenied):
            return error_response(PermissionDeniedException().code, "Finance account access is denied.")
        return super().handle_exception(exc)
    def get(self, request):
        memberships = Membership.objects.active().select_related("organization").filter(
            user=request.user,
            status=Membership.Status.ACTIVE,
            organization__status="active",
            organization__deleted_at__isnull=True,
        )
        readable_organization_ids = [
            membership.organization_id
            for membership in memberships
            if authorize(
                user=request.user,
                organization=membership.organization,
                permission_code="finance.read",
            ).allowed
        ]
        queryset = FinanceAccount.objects.active().filter(
            Q(owner_user=request.user) | Q(organization_id__in=readable_organization_ids)
        ).order_by("name", "created_at")
        ownership_type = request.query_params.get("ownership_type")
        if ownership_type in FinanceAccount.OwnershipType.values:
            queryset = queryset.filter(ownership_type=ownership_type)
        return success_response(FinanceAccountSerializer(queryset, many=True).data)
    def post(self, request):
        serializer = FinanceAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["ownership_type"] == "personal":
            account = FinanceAccount.objects.create(ownership_type="personal", owner_user=request.user, name=data["name"], account_type=data["account_type"], currency=data["currency"], metadata=data["metadata"])
        else:
            membership = get_active_membership(user=request.user, organization_id=data["organization_id"])
            if membership is None:
                return error_response(PermissionDeniedException().code, "Active organization membership is required.", status=403)
            decision = authorize(user=request.user, organization=membership.organization, permission_code="finance.write")
            if not decision.allowed:
                return error_response(PermissionDeniedException().code, "Finance account creation is not permitted.", status=403)
            account = FinanceAccount.objects.create(ownership_type="business", organization=membership.organization, name=data["name"], account_type=data["account_type"], currency=data["currency"], metadata=data["metadata"])
        return success_response(FinanceAccountSerializer(account).data, status=201)
