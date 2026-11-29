export type HealthProfile = {
  id: string;
  ownerId: string;
  displayName: string;
  dateOfBirth: string | null;
  status: 'active' | 'archived';
  createdAt: string;
  updatedAt: string;
};

export type MedicalRecord = {
  id: string;
  profileId: string;
  recordType: string;
  title: string;
  description: string;
  occurredAt: string;
  sourceType: string;
  sourceName: string;
  facilityName: string;
  clinicianName: string;
  verificationStatus: 'unverified' | 'verified' | 'disputed';
  recordedById: string;
  createdAt: string;
  updatedAt: string;
};

type ApiEnvelope<T> = { data: T };

export class HealthApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = 'HealthApiError';
  }
}

export class HealthApiClient {
  constructor(
    private readonly baseUrl: string,
    private readonly getAccessToken: () => Promise<string | null>,
  ) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const token = await this.getAccessToken();
    if (!token) throw new HealthApiError('Silakan masuk ke akun Nexora terlebih dahulu.', 401);

    const response = await fetch(`${this.baseUrl.replace(/\\/$/, '')}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        Authorization: `Bearer ${token}`,
        ...init.headers,
      },
    });

    if (!response.ok) {
      throw new HealthApiError(
        response.status === 404 ? 'Data tidak ditemukan atau Anda tidak memiliki akses.' : 'Permintaan data kesehatan gagal.',
        response.status,
      );
    }
    return response.json() as Promise<T>;
  }

  async listProfiles(): Promise<HealthProfile[]> {
    const result = await this.request<ApiEnvelope<HealthProfile[]>>('/api/v1/health/profiles/');
    return result.data;
  }

  async createProfile(input: { display_name: string; date_of_birth?: string | null }): Promise<HealthProfile> {
    const result = await this.request<ApiEnvelope<HealthProfile>>('/api/v1/health/profiles/', {
      method: 'POST',
      body: JSON.stringify(input),
    });
    return result.data;
  }

  async listRecords(profileId: string): Promise<MedicalRecord[]> {
    const result = await this.request<ApiEnvelope<MedicalRecord[]>>(
      `/api/v1/health/profiles/${encodeURIComponent(profileId)}/records/`,
    );
    return result.data;
  }
}