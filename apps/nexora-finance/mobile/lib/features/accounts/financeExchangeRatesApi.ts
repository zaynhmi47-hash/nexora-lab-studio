import { useCallback } from 'react';

import { useNexoraApi } from '@/lib/api/NexoraApiProvider';
import type { FinanceCurrency } from './accountApi';

export interface FinanceExchangeRate {
  id: string;
  account_id: string;
  base_currency: FinanceCurrency;
  quote_currency: FinanceCurrency;
  rate: string;
  observed_at: string;
  source: string;
  reference: string;
  recorded_by_id: string | null;
  created_at: string;
}

export interface CreateFinanceExchangeRateInput {
  baseCurrency: FinanceCurrency;
  quoteCurrency: FinanceCurrency;
  rate: string;
  observedAt: string;
  source: string;
  reference?: string;
}

export function useFinanceExchangeRatesApi(accountId: string) {
  const api = useNexoraApi();

  const listRates = useCallback(async () => {
    const response = await api.request<FinanceExchangeRate[]>(
      '/api/v1/finance/accounts/' + accountId + '/exchange-rates/',
    );
    return response.data;
  }, [accountId, api]);

  const createRate = useCallback(async (input: CreateFinanceExchangeRateInput) => {
    const response = await api.request<FinanceExchangeRate>(
      '/api/v1/finance/accounts/' + accountId + '/exchange-rates/',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          base_currency: input.baseCurrency,
          quote_currency: input.quoteCurrency,
          rate: input.rate,
          observed_at: input.observedAt,
          source: input.source,
          reference: input.reference ?? '',
        }),
      },
    );
    return response.data;
  }, [accountId, api]);

  return { listRates, createRate };
}
