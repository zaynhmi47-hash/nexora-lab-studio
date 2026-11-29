import { useCallback, useRef } from 'react';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { AccountTransaction } from '@/lib/features/accounts/accountTransactionsApi';

export function useAccountReversalsApi(accountId: string) {
  const api = useNexoraApi();
  const pendingKeys = useRef(new Map<string, string>());

  const reverseTransaction = useCallback(async (transactionId: string, description = '') => {
    const key = pendingKeys.current.get(transactionId) ??
      'reversal-mobile:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 10);
    pendingKeys.current.set(transactionId, key);
    try {
      const response = await api.request<AccountTransaction>(
        '/api/v1/finance/accounts/' + encodeURIComponent(accountId) +
          '/transactions/' + encodeURIComponent(transactionId) + '/reverse/',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
          body: JSON.stringify({ description }),
        },
      );
      pendingKeys.current.delete(transactionId);
      return response.data;
    } catch (error) {
      // Keep the same key after an uncertain network result so retries remain idempotent.
      throw error;
    }
  }, [accountId, api]);

  return { reverseTransaction };
}
