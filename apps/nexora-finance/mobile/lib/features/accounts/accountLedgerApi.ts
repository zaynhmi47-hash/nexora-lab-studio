import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';

export type FinanceLedgerAccountType = 'asset' | 'liability' | 'income' | 'expense' | 'clearing';

export interface FinanceLedgerAccount {
  id: string;
  account_type: FinanceLedgerAccountType;
  name: string;
  is_system: boolean;
  created_at: string;
  debit_total_minor: number;
  credit_total_minor: number;
  balance_minor: number;
}

export interface FinanceJournalLine {
  id: string;
  line_number: number;
  ledger_account: FinanceLedgerAccount;
  debit_minor: number;
  credit_minor: number;
  memo: string;
}

export interface FinanceJournalEntry {
  id: string;
  transaction_id: string;
  entry_date: string;
  description: string;
  debit_total_minor: number;
  credit_total_minor: number;
  status: 'posted';
  posted_at: string | null;
  lines: FinanceJournalLine[];
}

export interface FinanceAccountLedger {
  accounts: FinanceLedgerAccount[];
  entries: FinanceJournalEntry[];
}

export function useFinanceAccountLedgerApi(accountId: string) {
  const api = useNexoraApi();
  const path = '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/ledger/';

  const getLedger = useCallback(async () => {
    const response = await api.request<FinanceAccountLedger>(path);
    return response.data;
  }, [api, path]);

  return { getLedger };
}
