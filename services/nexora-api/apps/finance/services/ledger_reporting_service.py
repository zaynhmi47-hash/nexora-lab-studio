from django.db.models import BigIntegerField, Q, Sum, Value
from django.db.models.functions import Coalesce

from apps.finance.models import FinanceJournalEntry, FinanceLedgerAccount


class FinanceLedgerReportingService:
    @staticmethod
    def _amounts(queryset, *, date_filter):
        line_filter = Q(
            journal_lines__entry__status=FinanceJournalEntry.Status.POSTED,
            journal_lines__entry__deleted_at__isnull=True,
            journal_lines__deleted_at__isnull=False,
        )
        # Keep the entry and line soft-delete predicates explicit in every aggregate.
        line_filter = Q(
            journal_lines__entry__status=FinanceJournalEntry.Status.POSTED,
            journal_lines__entry__deleted_at__isnull=True,
            journal_lines__deleted_at__isnull=False,
        )
        if date_filter:
            line_filter &= date_filter
        return queryset.annotate(
            debit_total_minor=Coalesce(
                Sum("journal_lines__debit_minor", filter=line_filter),
                Value(0),
                output_field=BigIntegerField(),
            ),
            credit_total_minor=Coalesce(
                Sum("journal_lines__credit_minor", filter=line_filter),
                Value(0),
                output_field=BigIntegerField(),
            ),
        )

    @classmethod
    def build_reports(cls, *, finance_account, start_date, end_date):
        through_end = Q(journal_lines__entry__entry_date__lte=end_date)
        period_filter = Q(
            journal_lines__entry__entry_date__gte=start_date,
            journal_lines__entry__entry_date__lte=end_date,
        )
        base = FinanceLedgerAccount.objects.active().filter(finance_account=finance_account)
        balances = cls._amounts(base, date_filter=through_end).order_by("account_type", "name")
        period = cls._amounts(base, date_filter=period_filter).order_by("account_type", "name")

        trial_balance = []
        trial_debit = 0
        trial_credit = 0
        for account in balances:
            debit = account.debit_total_minor or 0
            credit = account.credit_total_minor or 0
            normal_balance = debit - credit if account.account_type in {
                FinanceLedgerAccount.AccountType.ASSET,
                FinanceLedgerAccount.AccountType.EXPENSE,
            } else credit - debit
            trial_debit += debit
            trial_credit += credit
            trial_balance.append({
                "ledger_account_id": str(account.pk),
                "name": account.name,
                "account_type": account.account_type,
                "debit_minor": debit,
                "credit_minor": credit,
                "balance_minor": normal_balance,
            })

        income_lines = []
        expense_lines = []
        total_income = 0
        total_expense = 0
        for account in period:
            debit = account.debit_total_minor or 0
            credit = account.credit_total_minor or 0
            if account.account_type == FinanceLedgerAccount.AccountType.INCOME:
                amount = credit - debit
                total_income += amount
                if amount:
                    income_lines.append({"ledger_account_id": str(account.pk), "name": account.name, "amount_minor": amount})
            elif account.account_type == FinanceLedgerAccount.AccountType.EXPENSE:
                amount = debit - credit
                total_expense += amount
                if amount:
                    expense_lines.append({"ledger_account_id": str(account.pk), "name": account.name, "amount_minor": amount})

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "trial_balance": {
                "lines": trial_balance,
                "total_debit_minor": trial_debit,
                "total_credit_minor": trial_credit,
                "is_balanced": trial_debit == trial_credit,
            },
            "profit_loss": {
                "income_lines": income_lines,
                "expense_lines": expense_lines,
                "total_income_minor": total_income,
                "total_expense_minor": total_expense,
                "net_profit_minor": total_income - total_expense,
            },
        }
