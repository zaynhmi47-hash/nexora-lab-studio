from rest_framework import serializers

from apps.finance.currency import CURRENCY_EXPONENTS
from apps.finance.models import FinanceExchangeRate


class FinanceExchangeRateSerializer(serializers.ModelSerializer):
    account_id = serializers.UUIDField(read_only=True)
    recorded_by_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = FinanceExchangeRate
        fields = (
            "id",
            "account_id",
            "base_currency",
            "quote_currency",
            "rate",
            "observed_at",
            "source",
            "reference",
            "recorded_by_id",
            "created_at",
        )
        read_only_fields = fields


class FinanceExchangeRateCreateSerializer(serializers.Serializer):
    base_currency = serializers.ChoiceField(choices=tuple(CURRENCY_EXPONENTS))
    quote_currency = serializers.ChoiceField(choices=tuple(CURRENCY_EXPONENTS))
    rate = serializers.DecimalField(max_digits=24, decimal_places=12, min_value=0)
    observed_at = serializers.DateTimeField()
    source = serializers.CharField(max_length=120, allow_blank=False, trim_whitespace=True)
    reference = serializers.CharField(max_length=180, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["base_currency"] == attrs["quote_currency"]:
            raise serializers.ValidationError({
                "quote_currency": "Base and quote currencies must be different."
            })
        if attrs["rate"] <= 0:
            raise serializers.ValidationError({"rate": "Rate must be greater than zero."})
        return attrs
