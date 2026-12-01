import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { FinanceCurrency } from './accountApi';

export interface FinanceStatementLine {
  id: string;
  statement_import_id: string;
  external_id: string;
  transaction_date: string;
  direction: 'income' | 'expense';
  amount_minor: number;
  currency: FinanceCurrency;
  description: string;
  reference: string;
  status: 'pending' | 'matched' | 'duplicate' | 'ignored';
  matched_transaction_id: string | null;
  duplicate_of_id: string | null;
  match_method: 'automatic' | 'manual' | '';
  matched_at: string | null;
}

export interface FinanceCSVPreview {
  headers: string[];
  currency: FinanceCurrency;
  preview: Array<{
    transaction_date: string;
    direction: 'income' | 'expense';
    amount_minor: number;
    currency: FinanceCurrency;
    description: string;
    reference: string;
    external_id: string;
  }>;
  row_count: number;
  valid_count: number;
  error_count: number;
  errors: Array<{ row: number; message: string }>;
  can_import: boolean;
  debit_total_minor: number;
  credit_total_minor: number;
  net_movement_minor: number;
  balance_check: null | {
    opening_balance_minor: number;
    closing_balance_minor: number;
    expected_closing_balance_minor: number;
    difference_minor: number;
    is_balanced: boolean;
  };
}

export interface FinanceReconciliationCandidate {
  id: string;
  occurred_at: string;
  direction: 'income' | 'expense';
  amount_minor: number;
  currency: FinanceCurrency;
  description: string;
  reference: string;
}

export interface FinanceStatementImport {
  id: string;
  source_name: string;
  imported_count: number;
  status: 'imported' | 'reconciling' | 'completed' | 'cancelled';
  created_at: string;
}

interface ReconciliationResponse {
  imports: FinanceStatementImport[];
  lines: FinanceStatementLine[];
  candidate_transactions: FinanceReconciliationCandidate[];
}

export function useFinanceReconciliationApi(accountId: string) {
  const api = useNexoraApi();
  const base = '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/';

  const getReconciliation = useCallback(async () => {
    const response = await api.request<ReconciliationResponse>(base + 'statement-imports/');
    return response.data;
  }, [api, base]);

  const importStatement = useCallback(async (payload: {
    source_name: string;
    external_account_ref?: string;
    statement_start?: string;
    statement_end?: string;
    lines: Array<{
      external_id?: string;
      transaction_date: string;
      direction: 'income' | 'expense';
      amount_minor: number;
      currency: FinanceCurrency;
      description?: string;
      reference?: string;
    }>;
  }) => {
    const response = await api.request<{
      import: { id: string; source_name: string; imported_count: number; status: string; created_at: string };
      imported_count: number;
      duplicate_count: number;
    }>(base + 'statement-imports/', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    return response.data;
  }, [api, base]);

  const previewCsv = useCallback(async (csvText: string, mapping: Record<string, string>) => {
    const response = await api.request<FinanceCSVPreview>(base + 'statement-imports/csv-preview/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ csv_text: csvText, mapping }),
    });
    return response.data;
  }, [api, base]);

  const importCsv = useCallback(async (payload: {
    source_name: string;
    csv_text: string;
    mapping: Record<string, string>;
    idempotency_key: string;
  }) => {
    const response = await api.request<{
      import: { id: string; source_name: string; imported_count: number; status: string; created_at: string };
      imported_count: number;
      duplicate_count: number;
      replayed: boolean;
    }>(base + 'statement-imports/csv/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return response.data;
  }, [api, base]);

  const previewOfx = useCallback(async (ofxText: string) => {
    const response = await api.request<FinanceCSVPreview>(base + 'statement-imports/ofx-preview/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ofx_text: ofxText }),
    });
    return response.data;
  }, [api, base]);

  const importOfx = useCallback(async (payload: {
    source_name: string;
    ofx_text: string;
    idempotency_key: string;
    external_account_ref?: string;
  }) => {
    const response = await api.request<{
      import: FinanceStatementImport;
      imported_count: number;
      duplicate_count: number;
      replayed: boolean;
    }>(base + 'statement-imports/ofx/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return response.data;
  }, [api, base]);

  const cancelImport = useCallback(async (importId: string, reason: string) => {
    const response = await api.request<{
      import: FinanceStatementImport;
      cancelled_count: number;
      already_cancelled: boolean;
    }>(
      base + 'statement-imports/' + encodeURIComponent(importId) + '/cancel/',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reason }) },
    );
    return response.data;
  }, [api, base]);

  const autoMatch = useCallback(async () => {
    const response = await api.request<{ matched: number; unmatched: number; ambiguous: number; duplicates: number }>(
      base + 'reconcile/auto/',
      { method: 'POST' },
    );
    return response.data;
  }, [api, base]);

  const manualMatch = useCallback(async (statementLineId: string, transactionId: string, reason: string) => {
    const response = await api.request<FinanceStatementLine>(
      base + 'statement-lines/' + encodeURIComponent(statementLineId) + '/match/',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ transaction_id: transactionId, reason }) },
    );
    return response.data;
  }, [api, base]);

  return { getReconciliation, importStatement, previewCsv, importCsv, previewOfx, importOfx, cancelImport, autoMatch, manualMatch };
}
