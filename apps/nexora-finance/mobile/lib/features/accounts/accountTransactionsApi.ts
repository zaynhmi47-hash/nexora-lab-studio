import { useCallback, useRef } from 'react';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { FinanceCurrency } from './accountApi';
export type AccountTransactionDirection = 'income' | 'expense';
export interface AccountTransaction {
  id: string; reversal_of_id?: string | null; is_reversed?: boolean; account_id: string; organization_id: string | null; owner_user_id: string | null;
  direction: AccountTransactionDirection; amount_minor: number; currency: FinanceCurrency; category: string;
  description: string; occurred_at: string; status: 'posted' | 'void'; reference: string;
  metadata: Record<string, unknown>; created_at: string; updated_at: string;
}
export interface CreateAccountTransactionInput {
  direction: AccountTransactionDirection; amountMinor: number; currency?: FinanceCurrency; category: string;
  description?: string; occurredAt: string; idempotencyKey?: string;
}
export function useAccountTransactionsApi(accountId: string, currency: FinanceCurrency = 'IDR') {
  const api = useNexoraApi();
  const pendingKeys = useRef(new Map<string, string>());
  const basePath = '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/transactions/';
  const listTransactions = useCallback(async () => {
    const response = await api.request<AccountTransaction[]>(basePath);
    return response.data;
  }, [api, basePath]);
  const createTransaction = useCallback(async (input: CreateAccountTransactionInput) => {
    const payload = {
      direction: input.direction, amount_minor: input.amountMinor, currency,
      category: input.category, description: input.description ?? '',
      occurred_at: input.occurredAt, metadata: {},
    };
    const fingerprint = JSON.stringify(payload);
    const generatedKey = input.idempotencyKey ? undefined : pendingKeys.current.get(fingerprint) ?? (
      'account-mobile:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 10)
    );
    const idempotencyKey = input.idempotencyKey ?? generatedKey!;
    if (!input.idempotencyKey && generatedKey) pendingKeys.current.set(fingerprint, generatedKey);
    try {
      const response = await api.request<AccountTransaction>(basePath, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, idempotency_key: idempotencyKey }),
      });
      if (!input.idempotencyKey) pendingKeys.current.delete(fingerprint);
      return response.data;
    } catch (error) {
      // Keep the same key when a network failure makes the server result uncertain.
      throw error;
    }
  }, [api, basePath, currency]);
  return { listTransactions, createTransaction };
}
