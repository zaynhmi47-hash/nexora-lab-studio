import { useCallback } from 'react';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
export type AccountTransactionDirection = 'income' | 'expense';
export interface AccountTransaction {
  id: string; account_id: string; organization_id: string | null; owner_user_id: string | null;
  direction: AccountTransactionDirection; amount_minor: number; currency: 'IDR'; category: string;
  description: string; occurred_at: string; status: 'posted' | 'void'; reference: string;
  metadata: Record<string, unknown>; created_at: string; updated_at: string;
}
export interface CreateAccountTransactionInput {
  direction: AccountTransactionDirection; amountMinor: number; category: string;
  description?: string; occurredAt: string; idempotencyKey?: string;
}
export function useAccountTransactionsApi(accountId: string) {
  const api = useNexoraApi();
  const basePath = '/api/v1/finance/accounts/' + encodeURIComponent(accountId) + '/transactions/';
  const listTransactions = useCallback(async () => {
    const response = await api.request<AccountTransaction[]>(basePath);
    return response.data;
  }, [api, basePath]);
  const createTransaction = useCallback(async (input: CreateAccountTransactionInput) => {
    const response = await api.request<AccountTransaction>(basePath, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        direction: input.direction, amount_minor: input.amountMinor, currency: 'IDR',
        category: input.category, description: input.description ?? '',
        occurred_at: input.occurredAt,
        idempotency_key: input.idempotencyKey ?? 'account-mobile:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 10),
        metadata: {},
      }),
    });
    return response.data;
  }, [api, basePath]);
  return { listTransactions, createTransaction };
}
