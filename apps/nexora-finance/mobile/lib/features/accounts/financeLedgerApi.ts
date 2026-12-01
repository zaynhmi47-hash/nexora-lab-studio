import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { FinanceCurrency } from './accountApi';

export interface FinanceLedgerAccount {
  id: string;
  code: string;
  name: string;
  account_type: 'asset' | 'liability' | 'equity' | 'income' | 'expense';
  is_system: boolean;
  is_active: boolean;
  created_at: string;
  debit_total_minor: number;
  credit_total_minor: number;
  net_balance_minor: number;
}

export interface FinanceTrialBalance {
  currency?: FinanceCurrency;
  debit_total_minor: number;
  credit_total_minor: number;
  is_balanced: boolean;
}

export interface FinanceJournalLine {
  id: string;
  line_number: number;
  ledger_account: string;
  ledger_account_code: string;
  ledger_account_name: string;
  debit_minor: number;
  credit_minor: number;
  memo: string;
}

export interface FinanceJournalEntry {
  id: string;
  transaction_id: string;
  status: 'draft' | 'posted';
  description: string;
  posted_at: string | null;
  created_at: string;
  debit_total_minor: number;
  credit_total_minor: number;
  lines: FinanceJournalLine[];
}

export function useFinanceLedgerApi(accountId: string) {
  const api = useNexoraApi();

  const listLedgerAccounts = useCallback(async () => {
    const response = await api.request<FinanceLedgerAccount[]>(
      '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/ledger-accounts/',
    );
    return response.data;
  }, [accountId, api]);

  const getTrialBalance = useCallback(async () => {
    const response = await api.request<FinanceTrialBalance>(
      '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/trial-balance/',
    );
    return response.data;
  }, [accountId, api]);

  const listJournals = useCallback(async () => {
    const response = await api.request<FinanceJournalEntry[]>(
      '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/journals/',
    );
    return response.data;
  }, [accountId, api]);

  return { listLedgerAccounts, listJournals, getTrialBalance };
}
