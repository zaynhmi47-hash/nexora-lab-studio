import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Crypto from 'expo-crypto';
import { Platform } from 'react-native';

import type { TokenPort } from '@/lib/auth';

export interface ApiEnvelope<T> {
  data: T;
  meta?: Record<string, unknown>;
}

export class NexoraApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = 'NexoraApiError';
  }
}

export interface NexoraApiClient {
  request<T>(path: string, init?: RequestInit): Promise<ApiEnvelope<T>>;
}

export interface NexoraApiClientOptions {
  tokenPort?: TokenPort;
}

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
    })().catch((error) => {
      deviceIdPromise = undefined;
      throw error;
    });
  }
  return deviceIdPromise;
}

export function createNexoraApiClient(baseUrl: string, options: NexoraApiClientOptions = {}): NexoraApiClient {
  const normalizedBaseUrl = baseUrl.replace(/\/$/, '');

  return {
    async request<T>(path: string, init?: RequestInit): Promise<ApiEnvelope<T>> {
      const [token, deviceId] = await Promise.all([
        options.tokenPort?.getIdToken(),
        getStableDeviceId(),
      ]);
      const headers = new Headers(init?.headers);
      if (token && !headers.has('Authorization')) {
        headers.set('Authorization', `Bearer ${token.value}`);
      }
      if (!headers.has('X-Nexora-Device-ID')) {
        headers.set('X-Nexora-Device-ID', deviceId);
      }
      if (!headers.has('X-Nexora-Device-Platform')) {
        headers.set('X-Nexora-Device-Platform', Platform.OS);
      }

      const response = await fetch(`${normalizedBaseUrl}${path}`, {
        ...init,
        headers,
      });
      if (!response.ok) {
        throw new NexoraApiError(`Nexora API request failed with status ${response.status}`, response.status);
      }
      return (await response.json()) as ApiEnvelope<T>;
    },
  };
}
