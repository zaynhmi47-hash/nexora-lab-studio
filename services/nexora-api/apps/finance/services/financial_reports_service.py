from django.db.models import Sum
from apps.finance.models import FinanceJournalEntry, FinanceJournalLine, FinanceLedgerAccount


class FinanceFinancialReportsService:
    """Read-only financial statements derived exclusively from posted ledger journals."""

    @staticmethod
    def _journal_lines(*, account, start_date=None, end_date=None, as_of=None):
        records = FinanceJournalLine.objects.filter(
            entry__transaction__account=account,
            entry__status=FinanceJournalEntry.Status.POSTED,
        ).select_related("entry", "ledger_account")
        if as_of is not None:
            records = records.filter(entry__transaction__occurred_at__date__lte=as_of)
        else:
            if start_date is not None:
                records = records.filter(entry__transaction__occurred_at__date__gte=start_date)
            if end_date is not None:
                records = records.filter(entry__transaction__occurred_at__date__lte=end_date)
        return records

    @classmethod
    def income_statement(cls, *, account, start_date, end_date):
        lines = cls._journal_lines(account=account, start_date=start_date, end_date=end_date)
        totals = {}
        for row in lines.values(
            "ledger_account_id", "ledger_account__code", "ledger_account__name",
            "ledger_account__account_type",
        ).annotate(debit=Sum("debit_minor"), credit=Sum("credit_minor")):
            kind = row["ledger_account__account_type"]
            if kind not in {FinanceLedgerAccount.AccountType.INCOME, FinanceLedgerAccount.AccountType.EXPENSE}:
                continue
            amount = (row["credit"] or 0) - (row["debit"] or 0) if kind == FinanceLedgerAccount.AccountType.INCOME else (row["debit"] or 0) - (row["credit"] or 0)
            totals[kind] = totals.get(kind, 0) + amount
            row["balance_minor"] = amount
            row["code"] = row.pop("ledger_account__code")
            row["name"] = row.pop("ledger_account__name")
            row["account_type"] = row.pop("ledger_account__account_type")
            row.pop("ledger_account_id")
            row.pop("debit")
            row.pop("credit")
            totals.setdefault("lines", []).append(row)
        income = totals.get(FinanceLedgerAccount.AccountType.INCOME, 0)
        expense = totals.get(FinanceLedgerAccount.AccountType.EXPENSE, 0)
        return {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "currency": account.currency,
            "income_minor": income,
            "expense_minor": expense,
            "net_profit_minor": income - expense,
            "lines": totals.get("lines", []),
        }

    @classmethod
    def balance_sheet(cls, *, account, as_of):
        lines = cls._journal_lines(account=account, as_of=as_of)
        balances = {}
        for row in lines.values(
            "ledger_account_id", "ledger_account__code", "ledger_account__name",
            "ledger_account__account_type",
        ).annotate(debit=Sum("debit_minor"), credit=Sum("credit_minor")):
            kind = row["ledger_account__account_type"]
            balance = (row["debit"] or 0) - (row["credit"] or 0)
            if kind in {FinanceLedgerAccount.AccountType.LIABILITY, FinanceLedgerAccount.AccountType.EQUITY, FinanceLedgerAccount.AccountType.INCOME}:
                balance = -balance
            if kind in {FinanceLedgerAccount.AccountType.ASSET, FinanceLedgerAccount.AccountType.LIABILITY, FinanceLedgerAccount.AccountType.EQUITY}:
                balances.setdefault(kind, []).append({
                    "code": row["ledger_account__code"],
                    "name": row["ledger_account__name"],
                    "balance_minor": balance,
                })
        def total(kind):
            return sum(item["balance_minor"] for item in balances.get(kind, []))
        income_totals = lines.filter(
            ledger_account__account_type=FinanceLedgerAccount.AccountType.INCOME,
        ).aggregate(debit=Sum("debit_minor"), credit=Sum("credit_minor"))
        expense_totals = lines.filter(
            ledger_account__account_type=FinanceLedgerAccount.AccountType.EXPENSE,
        ).aggregate(debit=Sum("debit_minor"), credit=Sum("credit_minor"))
        income = (income_totals["credit"] or 0) - (income_totals["debit"] or 0)
        expense = (expense_totals["debit"] or 0) - (expense_totals["credit"] or 0)
        assets = total(FinanceLedgerAccount.AccountType.ASSET)
        liabilities = total(FinanceLedgerAccount.AccountType.LIABILITY)
        equity = total(FinanceLedgerAccount.AccountType.EQUITY)
        retained_earnings = income - expense
        total_equity = equity + retained_earnings
        return {
            "as_of": as_of.isoformat(),
            "currency": account.currency,
            "assets": balances.get(FinanceLedgerAccount.AccountType.ASSET, []),
            "liabilities": balances.get(FinanceLedgerAccount.AccountType.LIABILITY, []),
            "equity": balances.get(FinanceLedgerAccount.AccountType.EQUITY, []),
            "retained_earnings_minor": retained_earnings,
            "total_assets_minor": assets,
            "total_liabilities_minor": liabilities,
            "total_equity_minor": total_equity,
            "is_balanced": assets == liabilities + total_equity,
        }

    @classmethod
    def cash_flow(cls, *, account, start_date, end_date):
        cash_lines = cls._journal_lines(account=account, start_date=start_date, end_date=end_date).filter(
            ledger_account__code="1000-CASH",
        )
        totals = cash_lines.aggregate(
            inflow_minor=Sum("debit_minor"),
            outflow_minor=Sum("credit_minor"),
        )
        inflow = totals["inflow_minor"] or 0
        outflow = totals["outflow_minor"] or 0
        return {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "currency": account.currency,
            "cash_inflow_minor": inflow,
            "cash_outflow_minor": outflow,
            "net_cash_flow_minor": inflow - outflow,
            "scope": "System cash/bank ledger (1000-CASH); internal transfers net to zero within this finance account.",
        }
