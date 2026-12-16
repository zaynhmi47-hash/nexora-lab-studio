import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Crypto from 'expo-crypto';
import { Platform } from 'react-native';
import type { TokenPort } from '@/lib/auth';

export interface ApiEnvelope<T> { data: T; meta?: Record<string, unknown>; }

export class NexoraApiError extends Error {
  constructor(message: string, public readonly status: number, public readonly payload: unknown = null) {
    super(message);
    this.name = 'NexoraApiError';
  }
}

export interface NexoraApiClient { request<T>(path: string, init?: RequestInit): Promise<ApiEnvelope<T>>; }
export interface NexoraApiClientOptions { tokenPort?: TokenPort; }

const DEVICE_ID_KEY = '@nexora/device-id';
let deviceIdPromise: Promise<string> | undefined;

async function getStableDeviceId(): Promise<string> {
  if (!deviceIdPromise) {
    deviceIdPromise = (async () => {
      let id = await AsyncStorage.getItem(DEVICE_ID_KEY);
      if (!id) {
        id = Crypto.randomUUID();
        await AsyncStorage.setItem(DEVICE_ID_KEY, id);
      }
      return id;
    })().catch((error) => { deviceIdPromise = undefined; throw error; });
  }
  return deviceIdPromise;
}

function joinApiUrl(baseUrl: string, path: string): string {
  const origin = baseUrl.trim().replace(/\/+$/, '');
  if (!origin) throw new NexoraApiError('EXPO_PUBLIC_NEXORA_API_URL belum dikonfigurasi.', 0);
  return `${origin}/${path.replace(/^\/+/, '')}`;
}

async function readResponse(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    try { return await response.json(); } catch { return null; }
  }
  return (await response.text()) || null;
}

function getErrorMessage(payload: unknown, status: number): string {
  if (typeof payload === 'string' && payload.trim()) return payload;
  if (payload && typeof payload === 'object') {
    const body = payload as Record<string, unknown>;
    for (const key of ['detail', 'message', 'error']) {
      if (typeof body[key] === 'string' && body[key]) return body[key] as string;
    }
  }
  return `Nexora API request failed (${status}).`;
}

export function createNexoraApiClient(baseUrl: string, options: NexoraApiClientOptions = {}): NexoraApiClient {
  return {
    async request<T>(path: string, init: RequestInit = {}): Promise<ApiEnvelope<T>> {
      const [token, deviceId] = await Promise.all([options.tokenPort?.getIdToken(), getStableDeviceId()]);
      const headers = new Headers(init.headers);
      headers.set('Accept', 'application/json');
      if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token.value}`);
      if (!headers.has('X-Nexora-Device-ID')) headers.set('X-Nexora-Device-ID', deviceId);
      if (!headers.has('X-Nexora-Device-Platform')) headers.set('X-Nexora-Device-Platform', Platform.OS);
      if (init.body != null && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
        headers.set('Content-Type', 'application/json');
      }
      let response: Response;
      try {
        response = await fetch(joinApiUrl(baseUrl, path), { ...init, headers });
      } catch (error) {
        throw new NexoraApiError(error instanceof Error ? error.message : 'Tidak dapat terhubung ke Nexora API.', 0);
      }
      const payload = await readResponse(response);
      if (!response.ok) throw new NexoraApiError(getErrorMessage(payload, response.status), response.status, payload);
      return payload as ApiEnvelope<T>;
    },
  };
}
