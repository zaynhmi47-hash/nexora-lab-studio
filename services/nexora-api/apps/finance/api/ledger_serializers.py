from rest_framework import serializers

from apps.finance.models import FinanceJournalEntry, FinanceJournalLine, FinanceLedgerAccount


class FinanceLedgerAccountSerializer(serializers.ModelSerializer):
    debit_total_minor = serializers.IntegerField(read_only=True)
    credit_total_minor = serializers.IntegerField(read_only=True)
    balance_minor = serializers.SerializerMethodField()

    class Meta:
        model = FinanceLedgerAccount
        fields = (
            "id", "account_type", "name", "is_system", "created_at",
            "debit_total_minor", "credit_total_minor", "balance_minor",
        )
        read_only_fields = fields

    def get_balance_minor(self, obj):
        debit = getattr(obj, "debit_total_minor", 0) or 0
        credit = getattr(obj, "credit_total_minor", 0) or 0
        if obj.account_type in {
            FinanceLedgerAccount.AccountType.ASSET,
            FinanceLedgerAccount.AccountType.EXPENSE,
        }:
            return debit - credit
        return credit - debit


class FinanceJournalLineSerializer(serializers.ModelSerializer):
    ledger_account = FinanceLedgerAccountSerializer(read_only=True)

    class Meta:
        model = FinanceJournalLine
        fields = ("id", "line_number", "ledger_account", "debit_minor", "credit_minor", "memo")
        read_only_fields = fields


class FinanceJournalEntrySerializer(serializers.ModelSerializer):
    transaction_id = serializers.UUIDField(read_only=True)
    lines = FinanceJournalLineSerializer(many=True, read_only=True)

    class Meta:
        model = FinanceJournalEntry
        fields = (
            "id", "transaction_id", "entry_date", "description",
            "debit_total_minor", "credit_total_minor", "status", "posted_at", "lines",
        )
        read_only_fields = fields
