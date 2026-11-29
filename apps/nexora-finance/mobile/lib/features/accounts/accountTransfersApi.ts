import { useCallback, useRef } from 'react';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';

export interface AccountTransferInput {
  sourceAccountId: string;
  destinationAccountId: string;
  amountMinor: number;
  occurredAt: string;
  description?: string;
  idempotencyKey?: string;
}

export interface AccountTransferResult {
  reference: string;
  outgoing: { id: string; account_id: string; direction: 'expense'; amount_minor: number; status: 'posted' | 'void' };
  incoming: { id: string; account_id: string; direction: 'income'; amount_minor: number; status: 'posted' | 'void' };
}

export function useAccountTransfersApi() {
  const api = useNexoraApi();
  const pendingKeys = useRef(new Map<string, string>());

  const createTransfer = useCallback(async (input: AccountTransferInput) => {
    const payload = {
      source_account_id: input.sourceAccountId,
      destination_account_id: input.destinationAccountId,
      amount_minor: input.amountMinor,
      occurred_at: input.occurredAt,
      description: input.description ?? '',
    };
    const fingerprint = JSON.stringify(payload);
    const key = input.idempotencyKey ?? pendingKeys.current.get(fingerprint) ??
      'transfer-mobile:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 10);
    if (!input.idempotencyKey) pendingKeys.current.set(fingerprint, key);
    try {
      const response = await api.request<AccountTransferResult>('/api/v1/finance/transfers/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
        body: JSON.stringify(payload),
      });
      if (!input.idempotencyKey) pendingKeys.current.delete(fingerprint);
      return response.data;
    } catch (error) {
      // Retain the key if the network outcome is uncertain so retry cannot duplicate a transfer.
      throw error;
    }
  }, [api]);

  return { createTransfer };
}
