from rest_framework import serializers
from apps.finance.models import FinanceAccount
from apps.finance.services.currency_service import CURRENCY_EXPONENTS

class FinanceAccountSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True)
    owner_user_id = serializers.UUIDField(read_only=True)
    organization_id = serializers.UUIDField(read_only=True)
    class Meta:
        model = FinanceAccount
        fields = ("id", "ownership_type", "owner_user_id", "organization_id", "name", "account_type", "currency", "status", "metadata", "created_at", "updated_at")
        read_only_fields = ("id", "owner_user_id", "organization_id", "status", "created_at", "updated_at")

class FinanceAccountCreateSerializer(serializers.Serializer):
    ownership_type = serializers.ChoiceField(choices=FinanceAccount.OwnershipType.choices)
    name = serializers.CharField(max_length=100)
    account_type = serializers.ChoiceField(choices=FinanceAccount.AccountType.choices, default=FinanceAccount.AccountType.CASH)
    currency = serializers.ChoiceField(choices=tuple(CURRENCY_EXPONENTS), default="IDR")
    organization_id = serializers.UUIDField(required=False)
    metadata = serializers.DictField(required=False, default=dict)
    def validate(self, attrs):
        if attrs["ownership_type"] == "personal" and attrs.get("organization_id"):
            raise serializers.ValidationError({"organization_id": "Personal accounts cannot be attached to an organization."})
        if attrs["ownership_type"] == "business" and not attrs.get("organization_id"):
            raise serializers.ValidationError({"organization_id": "Business accounts require an organization_id."})
        return attrs
