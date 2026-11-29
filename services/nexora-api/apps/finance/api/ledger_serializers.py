from rest_framework import serializers

from apps.finance.models import FinanceJournalEntry, FinanceLedgerAccount, FinanceJournalLine


class FinanceLedgerAccountSerializer(serializers.ModelSerializer):
    debit_total_minor = serializers.IntegerField(read_only=True)
    credit_total_minor = serializers.IntegerField(read_only=True)
    net_balance_minor = serializers.SerializerMethodField()

    class Meta:
        model = FinanceLedgerAccount
        fields = ("id", "code", "name", "account_type", "is_system", "is_active", "created_at", "debit_total_minor", "credit_total_minor", "net_balance_minor")
        read_only_fields = fields

    def get_net_balance_minor(self, obj):
        debit = getattr(obj, "debit_total_minor", 0) or 0
        credit = getattr(obj, "credit_total_minor", 0) or 0
        if obj.account_type in {FinanceLedgerAccount.AccountType.ASSET, FinanceLedgerAccount.AccountType.EXPENSE}:
            return debit - credit
        return credit - debit


class FinanceJournalLineSerializer(serializers.ModelSerializer):
    ledger_account_code = serializers.CharField(source="ledger_account.code", read_only=True)
    ledger_account_name = serializers.CharField(source="ledger_account.name", read_only=True)

    class Meta:
        model = FinanceJournalLine
        fields = ("id", "line_number", "ledger_account", "ledger_account_code", "ledger_account_name", "debit_minor", "credit_minor", "memo")
        read_only_fields = fields


class FinanceJournalEntrySerializer(serializers.ModelSerializer):
    lines = FinanceJournalLineSerializer(many=True, read_only=True)
    transaction_id = serializers.UUIDField(read_only=True)
    debit_total_minor = serializers.SerializerMethodField()
    credit_total_minor = serializers.SerializerMethodField()

    class Meta:
        model = FinanceJournalEntry
        fields = ("id", "transaction_id", "status", "description", "posted_at", "created_at", "debit_total_minor", "credit_total_minor", "lines")
        read_only_fields = fields

    def get_debit_total_minor(self, obj):
        return sum(line.debit_minor for line in obj.lines.all())

    def get_credit_total_minor(self, obj):
        return sum(line.credit_minor for line in obj.lines.all())
