import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';

export interface FinanceTrialBalanceLine {
  ledger_account_id: string;
  name: string;
  account_type: 'asset' | 'liability' | 'income' | 'expense' | 'clearing';
  debit_minor: number;
  credit_minor: number;
  balance_minor: number;
}

export interface FinanceLedgerReports {
  start_date: string;
  end_date: string;
  trial_balance: {
    lines: FinanceTrialBalanceLine[];
    total_debit_minor: number;
    total_credit_minor: number;
    is_balanced: boolean;
  };
  profit_loss: {
    income_lines: Array<{ ledger_account_id: string; name: string; amount_minor: number }>;
    expense_lines: Array<{ ledger_account_id: string; name: string; amount_minor: number }>;
    total_income_minor: number;
    total_expense_minor: number;
    net_profit_minor: number;
  };
}

export function useFinanceLedgerReportsApi(accountId: string) {
  const api = useNexoraApi();
  const getReports = useCallback(async (startDate: string, endDate: string) => {
    const query = '?start_date=' + encodeURIComponent(startDate) + '&end_date=' + encodeURIComponent(endDate);
    const response = await api.request<FinanceLedgerReports>(
      '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/reports/' + query,
    );
    return response.data;
  }, [api, accountId]);

  return { getReports };
}
