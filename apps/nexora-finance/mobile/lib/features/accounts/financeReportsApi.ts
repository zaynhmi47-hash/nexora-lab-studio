import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { FinanceCurrency } from '@/lib/features/accounts/accountApi';

export interface FinanceIncomeStatement {
  period_start: string;
  period_end: string;
  currency: FinanceCurrency;
  income_minor: number;
  expense_minor: number;
  net_profit_minor: number;
  lines: Array<{ code: string; name: string; account_type: 'income' | 'expense'; balance_minor: number }>;
}

export interface FinanceBalanceSheet {
  as_of: string;
  currency: FinanceCurrency;
  assets: Array<{ code: string; name: string; balance_minor: number }>;
  liabilities: Array<{ code: string; name: string; balance_minor: number }>;
  equity: Array<{ code: string; name: string; balance_minor: number }>;
  retained_earnings_minor: number;
  total_assets_minor: number;
  total_liabilities_minor: number;
  total_equity_minor: number;
  is_balanced: boolean;
}

export interface FinanceCashFlow {
  period_start: string;
  period_end: string;
  currency: FinanceCurrency;
  cash_inflow_minor: number;
  cash_outflow_minor: number;
  net_cash_flow_minor: number;
  scope: string;
}

export function useFinanceReportsApi(accountId: string) {
  const api = useNexoraApi();
  const base = '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/reports/';

  const getIncomeStatement = useCallback(async (startDate: string, endDate: string) => {
    const response = await api.request<FinanceIncomeStatement>(
      base + 'income-statement/?start_date=' + startDate + '&end_date=' + endDate,
    );
    return response.data;
  }, [api, base]);

  const getBalanceSheet = useCallback(async (asOf: string) => {
    const response = await api.request<FinanceBalanceSheet>(
      base + 'balance-sheet/?as_of=' + asOf,
    );
    return response.data;
  }, [api, base]);

  const getCashFlow = useCallback(async (startDate: string, endDate: string) => {
    const response = await api.request<FinanceCashFlow>(
      base + 'cash-flow/?start_date=' + startDate + '&end_date=' + endDate,
    );
    return response.data;
  }, [api, base]);

  return { getIncomeStatement, getBalanceSheet, getCashFlow };
}
