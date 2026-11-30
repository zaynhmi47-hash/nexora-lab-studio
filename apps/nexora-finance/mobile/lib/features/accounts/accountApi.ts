import { useCallback } from 'react';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';

export type FinanceAccountOwnership = 'personal' | 'business';
export type FinanceCurrency = 'IDR' | 'USD' | 'EUR' | 'GBP' | 'JPY' | 'SGD' | 'AUD' | 'CAD' | 'CHF' | 'CNY' | 'INR' | 'KRW' | 'THB' | 'MYR' | 'PHP' | 'VND' | 'AED' | 'SAR' | 'NZD' | 'HKD' | 'KWD' | 'BHD' | 'OMR';
export type FinanceAccountType = 'cash' | 'bank' | 'savings' | 'e_wallet' | 'credit_card' | 'other';
export interface FinanceAccount {
  id: string;
  ownership_type: FinanceAccountOwnership;
  owner_user_id: string | null;
  organization_id: string | null;
  name: string;
  account_type: FinanceAccountType;
  currency: FinanceCurrency;
  status: 'active' | 'archived';
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}
export interface CreateFinanceAccountInput {
  ownershipType: FinanceAccountOwnership;
  name: string;
  accountType?: FinanceAccountType;
  organizationId?: string;
  currency?: FinanceCurrency;
  metadata?: Record<string, unknown>;
}
export function useFinanceAccountsApi() {
  const api = useNexoraApi();
  const listAccounts = useCallback(async (ownershipType?: FinanceAccountOwnership) => {
    const query = ownershipType ? '?ownership_type=' + ownershipType : '';
    const response = await api.request<FinanceAccount[]>('/api/v1/finance/accounts/' + query);
    return response.data;
  }, [api]);
  const createAccount = useCallback(async (input: CreateFinanceAccountInput) => {
    const response = await api.request<FinanceAccount>('/api/v1/finance/accounts/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ownership_type: input.ownershipType,
        name: input.name,
        account_type: input.accountType ?? 'cash',
        currency: input.currency ?? 'IDR',
        ...(input.organizationId ? { organization_id: input.organizationId } : {}),
        metadata: input.metadata ?? {},
      }),
    });
    return response.data;
  }, [api]);
  return { listAccounts, createAccount };
}
