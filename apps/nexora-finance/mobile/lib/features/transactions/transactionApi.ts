import { useCallback, useMemo, useRef } from 'react';

import { useTenantApi } from '@/lib/api/tenant';
import type { CreateTransactionInput, FinanceTransaction, TransactionDirection, TransactionStatus } from './types';

interface ApiTransaction {
  id: string;
  organization_id: string;
  direction: FinanceTransaction['direction'];
  amount_minor: number;
  currency: 'IDR';
  category: string;
  description: string;
  occurred_at: string;
  status: FinanceTransaction['status'];
  reference: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface TransactionListFilters {
  direction?: TransactionDirection;
  status?: TransactionStatus;
  startDate?: string;
  endDate?: string;
  page?: number;
  pageSize?: number;
}

export interface TransactionListResult {
  transactions: FinanceTransaction[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

export interface UpdateTransactionInput {
  direction?: TransactionDirection;
  amountMinor?: number;
  currency?: 'IDR';
  category?: string;
  description?: string;
  occurredAt?: string;
  reference?: string;
  metadata?: Record<string, unknown>;
}

function mapTransaction(item: ApiTransaction): FinanceTransaction {
  return {
    id: item.id, organizationId: item.organization_id, direction: item.direction,
    amountMinor: item.amount_minor, currency: item.currency, category: item.category,
    description: item.description, occurredAt: item.occurred_at, status: item.status,
    reference: item.reference, metadata: item.metadata, createdAt: item.created_at, updatedAt: item.updated_at,
  };
}

function makeIdempotencyKey(): string {
  return 'finance-mobile:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 14);
}

export function useTransactionApi() {
  const tenantApi = useTenantApi();
  const pendingIdempotencyKeys = useRef(new Map<string, string>());

  const listTransactions = useCallback(async (filters: TransactionListFilters = {}): Promise<TransactionListResult> => {
    const params = new URLSearchParams();
    if (filters.direction) params.set('direction', filters.direction);
    if (filters.status) params.set('status', filters.status);
    if (filters.startDate) params.set('start_date', filters.startDate);
    if (filters.endDate) params.set('end_date', filters.endDate);
    if (filters.page) params.set('page', String(filters.page));
    if (filters.pageSize) params.set('page_size', String(filters.pageSize));
    const query = params.toString();
    const response = await tenantApi.request<ApiTransaction[]>('/finance/transactions/' + (query ? '?' + query : ''));
    const pagination = (response.meta?.pagination ?? {}) as Record<string, unknown>;
    const page = Number(pagination.page ?? filters.page ?? 1);
    const pageSize = Number(pagination.page_size ?? filters.pageSize ?? response.data.length);
    const total = Number(pagination.total ?? response.data.length);
    const totalPages = Number(pagination.total_pages ?? (total > 0 ? Math.ceil(total / Math.max(pageSize, 1)) : 1));
    return { transactions: response.data.map(mapTransaction), page, pageSize, total, totalPages };
  }, [tenantApi]);

  const getTransaction = useCallback(async (id: string) => {
    const response = await tenantApi.request<ApiTransaction>('/finance/transactions/' + encodeURIComponent(id) + '/');
    return mapTransaction(response.data);
  }, [tenantApi]);

  const createTransaction = useCallback(async (input: CreateTransactionInput) => {
    const payload = {
      direction: input.direction,
      amount_minor: input.amountMinor,
      currency: input.currency ?? 'IDR',
      category: input.category,
      description: input.description ?? '',
      occurred_at: input.occurredAt,
      reference: input.reference ?? '',
      metadata: input.metadata ?? {},
    };
    const requestFingerprint = JSON.stringify(payload);
    const generatedKey = input.idempotencyKey
      ? undefined
      : pendingIdempotencyKeys.current.get(requestFingerprint) ?? makeIdempotencyKey();
    const idempotencyKey = input.idempotencyKey ?? generatedKey!;
    if (!input.idempotencyKey && generatedKey) {
      pendingIdempotencyKeys.current.set(requestFingerprint, generatedKey);
    }

    try {
      const response = await tenantApi.request<ApiTransaction>('/finance/transactions/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, idempotency_key: idempotencyKey }),
      });
      if (!input.idempotencyKey) pendingIdempotencyKeys.current.delete(requestFingerprint);
      return mapTransaction(response.data);
    } catch (error) {
      // Retain the generated key so a retry after a network/response failure replays safely.
      throw error;
    }
  }, [tenantApi]);

  const updateTransaction = useCallback(async (id: string, input: UpdateTransactionInput) => {
    const response = await tenantApi.request<ApiTransaction>('/finance/transactions/' + encodeURIComponent(id) + '/', {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...(input.direction !== undefined && { direction: input.direction }),
        ...(input.amountMinor !== undefined && { amount_minor: input.amountMinor }),
        ...(input.currency !== undefined && { currency: input.currency }),
        ...(input.category !== undefined && { category: input.category }),
        ...(input.description !== undefined && { description: input.description }),
        ...(input.occurredAt !== undefined && { occurred_at: input.occurredAt }),
        ...(input.reference !== undefined && { reference: input.reference }),
        ...(input.metadata !== undefined && { metadata: input.metadata }),
      }),
    });
    return mapTransaction(response.data);
  }, [tenantApi]);

  const voidTransaction = useCallback(async (id: string) => {
    const response = await tenantApi.request<ApiTransaction>('/finance/transactions/' + encodeURIComponent(id) + '/', { method: 'DELETE' });
    return mapTransaction(response.data);
  }, [tenantApi]);

  return useMemo(() => ({
    ...tenantApi, listTransactions, getTransaction, createTransaction, updateTransaction, voidTransaction,
  }), [tenantApi, listTransactions, getTransaction, createTransaction, updateTransaction, voidTransaction]);
}
