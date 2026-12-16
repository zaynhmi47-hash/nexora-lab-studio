import { getNexoraCoreAccessToken } from '@/services/firebaseAuth';

export type NexoraTokenProvider = () => Promise<string | null>;
export interface NexoraApiClientOptions { getToken?: NexoraTokenProvider; headers?: Record<string, string>; }

export class NexoraApiError extends Error {
  constructor(message: string, public readonly status: number, public readonly payload: unknown = null) {
    super(message);
    this.name = 'NexoraApiError';
  }
}

function buildUrl(baseUrl: string, path: string): string {
  const origin = baseUrl.trim().replace(/\/+$/, '');
  if (!origin) throw new NexoraApiError('EXPO_PUBLIC_NEXORA_API_URL belum dikonfigurasi. Isi URL backend pada file .env.', 0);
  return `${origin}/${path.replace(/^\/+/, '')}`;
}

async function parseResponse(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    try { return await response.json(); } catch { return null; }
  }
  return (await response.text()) || null;
}

function messageFromPayload(payload: unknown, status: number): string {
  if (typeof payload === 'string' && payload.trim()) return payload;
  if (payload && typeof payload === 'object') {
    const body = payload as Record<string, unknown>;
    for (const key of ['detail', 'message', 'error']) {
      if (typeof body[key] === 'string' && body[key]) return body[key] as string;
    }
  }
  return `Nexora API request failed (${status}).`;
}

export function createNexoraApiClient(
  baseUrl = process.env.EXPO_PUBLIC_NEXORA_API_URL ?? '',
  options: NexoraApiClientOptions = {},
) {
  const getToken = options.getToken ?? getNexoraCoreAccessToken;
  return {
    async request<T>(path: string, init: RequestInit = {}): Promise<T> {
      const token = await getToken();
      const headers = new Headers(options.headers);
      new Headers(init.headers).forEach((value, key) => headers.set(key, value));
      headers.set('Accept', 'application/json');
      if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);
      if (init.body != null && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
        headers.set('Content-Type', 'application/json');
      }
      let response: Response;
      try {
        response = await fetch(buildUrl(baseUrl, path), { ...init, headers });
      } catch (error) {
        throw new NexoraApiError(error instanceof Error ? error.message : 'Tidak dapat terhubung ke Nexora API.', 0);
      }
      const payload = await parseResponse(response);
      if (!response.ok) throw new NexoraApiError(messageFromPayload(payload, response.status), response.status, payload);
      return payload as T;
    },
  };
}

export const nexoraApi = createNexoraApiClient();
