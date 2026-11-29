export type HealthProfile = {
  id: string;
  displayName: string;
  dateOfBirth: string | null;
  status: 'active' | 'inactive' | string;
};

export type MedicalRecord = {
  id: string;
  profileId: string;
  recordType: string;
  title: string;
  description: string;
  occurredAt: string;
  sourceType: string;
  verificationStatus: string;
};

type ApiEnvelope<T> = { data: T };

let accessTokenProvider: (() => Promise<string | null>) | null = null;

export function configureHealthSession(provider: () => Promise<string | null>) {
  accessTokenProvider = provider;
}

function apiBaseUrl() {
  const value = process.env.EXPO_PUBLIC_NEXORA_API_URL?.trim();
  return value ? value.replace(/\/$/, '') : null;
}

async function request<T>(path: string): Promise<T> {
  const baseUrl = apiBaseUrl();
  if (!baseUrl) throw new Error('API URL belum dikonfigurasi.');
  if (!accessTokenProvider) throw new Error('Sesi Nexora belum dihubungkan.');
  const token = await accessTokenProvider();
  if (!token) throw new Error('Silakan masuk menggunakan akun Nexora.');

  const response = await fetch(`${baseUrl}/api/v1/health${path}`, {
    headers: { Accept: 'application/json', Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    if (response.status === 401) throw new Error('Sesi berakhir. Silakan masuk kembali.');
    if (response.status === 404) throw new Error('Data kesehatan tidak ditemukan atau akses tidak diberikan.');
    throw new Error(`Permintaan gagal (HTTP ${response.status}).`);
  }
  const body = (await response.json()) as ApiEnvelope<T>;
  return body.data;
}

export const healthApi = {
  listProfiles: () => request<HealthProfile[]>('/profiles/'),
  listRecords: (profileId: string) =>
    request<MedicalRecord[]>(`/profiles/${encodeURIComponent(profileId)}/records/`),
};
