export type HealthAccessGrant = {
  granteeId: string;
  role: 'caregiver' | 'clinician' | 'viewer';
  scopes: string[];
  expiresAt: string | null;
  revokedAt: string | null;
  consentId: string | null;
  consentStatus: 'granted' | 'revoked' | 'expired' | 'missing';
  policyVersion: string | null;
  grantedAt: string;
  isActive: boolean;
};

export type CreateHealthAccessGrant = {
  grantee_id: string;
  scopes: string[];
  policy_version: string;
  role?: HealthAccessGrant['role'];
  expires_at?: string | null;
};

export type HealthProfile = {
  id: string;
  displayName: string;
  dateOfBirth: string | null;
  status: 'active' | 'inactive' | string;
};

export type MedicalRecordAttachment = {
  id: string;
  recordId: string;
  filename: string;
  contentType: string;
  sizeBytes: number;
  checksumSha256: string;
  scanStatus: 'pending' | 'scanning' | 'clean' | 'quarantined';
  scannedAt: string | null;
  createdAt: string;
};

export type MedicalRecordRevision = {\n  id: string;\n  revisionNumber: number;\n  snapshot: Record<string, string>;\n  changeReason: string;\n  changedById: string;\n  createdAt: string;\n};\n\nexport type MedicalRecord = {
  id: string;
  profileId: string;
  recordType: string;
  title: string;
  description: string;
  occurredAt: string;
  sourceType: string;
  verificationStatus: string;
};

export type CreateHealthProfile = { display_name: string; date_of_birth?: string | null };

export type CreateMedicalRecord = {
  record_type: MedicalRecord['recordType'];
  title: string;
  description?: string;
  occurred_at: string;
  source_type: 'patient_reported' | 'clinician_document' | 'imported' | 'other';
  source_name?: string;
  facility_name?: string;
  clinician_name?: string;
};

export type VitalMeasurement = {
  id: string;
  profileId: string;
  metric: VitalMetric;
  value: string;
  secondaryValue: string | null;
  unit: string;
  measuredAt: string;
  sourceType: string;
  sourceLabel: string;
  notes: string;
};

export type Medication = {
  id: string;
  profileId: string;
  name: string;
  activeIngredient: string;
  dosage: string;
  route: 'oral' | 'topical' | 'inhaled' | 'injection' | 'other';
  frequency: 'daily' | 'twice_daily' | 'three_times_daily' | 'weekly' | 'as_needed' | 'custom';
  scheduleTimes: string[];
  daysOfWeek: number[];
  instructions: string;
  prescriberName: string;
  startDate: string;
  endDate: string | null;
  status: 'active' | 'paused' | 'completed' | 'discontinued';
  sourceType: 'self_reported' | 'clinician' | 'imported';
};

export type CreateMedication = {
  name: string;
  active_ingredient?: string;
  dosage: string;
  route?: Medication['route'];
  frequency: Medication['frequency'];
  schedule_times?: string[];
  days_of_week?: number[];
  instructions?: string;
  prescriber_name?: string;
  start_date: string;
  end_date?: string | null;
  status?: Medication['status'];
  source_type?: Medication['sourceType'];
};

export type MedicationDoseLog = {
  id: string;
  medicationId: string;
  scheduledFor: string;
  status: 'taken' | 'skipped';
  takenAt: string | null;
  notes: string;
  createdAt: string;
};

export type CreateMedicationDoseLog = {
  scheduled_for: string;
  status: MedicationDoseLog['status'];
  taken_at?: string | null;
  notes?: string;
};

export type VitalMetric =
  | 'blood_pressure'
  | 'heart_rate'
  | 'body_temperature'
  | 'body_weight'
  | 'height'
  | 'blood_glucose'
  | 'oxygen_saturation';

export type CreateVitalMeasurement = {
  metric: VitalMetric;
  value: string;
  secondary_value?: string;
  unit: string;
  measured_at: string;
  source_type: 'self_reported' | 'device' | 'clinician' | 'imported';
  source_label?: string;
  notes?: string;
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const baseUrl = apiBaseUrl();
  if (!baseUrl) throw new Error('API URL belum dikonfigurasi.');
  if (!accessTokenProvider) throw new Error('Sesi Nexora belum dihubungkan.');
  const token = await accessTokenProvider();
  if (!token) throw new Error('Silakan masuk menggunakan akun Nexora.');

  const response = await fetch(`${baseUrl}/api/v1/health${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${token}`,
      ...(init.body && !(typeof FormData !== 'undefined' && init.body instanceof FormData)
        ? { 'Content-Type': 'application/json' }
        : {}),
      ...init.headers,
    },
  });
  if (!response.ok) {
    if (response.status === 401) throw new Error('Sesi berakhir. Silakan masuk kembali.');
    if (response.status === 403 || response.status === 404) throw new Error('Data kesehatan tidak ditemukan atau akses tidak diberikan.');
    if (response.status === 400) {
      const body = await response.json().catch(() => null);
      const detail = body?.detail ?? body?.data ?? 'Data pengukuran tidak valid.';
      throw new Error(typeof detail === 'string' ? detail : 'Periksa kembali nilai dan satuan pengukuran.');
    }
    throw new Error(`Permintaan gagal (HTTP ${response.status}).`);
  }
  if (response.status === 204 || response.status === 202) return undefined as T;
  const body = (await response.json()) as ApiEnvelope<T>;
  return body.data;
}

export const healthApi = {
  listProfiles: () => request<HealthProfile[]>('/profiles/'),
  listAccessGrants: (profileId: string) =>
    request<HealthAccessGrant[]>(`/profiles/${encodeURIComponent(profileId)}/access-grants/`),
  grantProfileAccess: (profileId: string, payload: CreateHealthAccessGrant) =>
    request<HealthAccessGrant>(`/profiles/${encodeURIComponent(profileId)}/access-grants/`, {
      method: 'POST', body: JSON.stringify(payload),
    }),
  revokeProfileAccess: (profileId: string, granteeId: string) =>
    request<{ revoked: boolean }>(`/profiles/${encodeURIComponent(profileId)}/access-grants/`, {
      method: 'DELETE', body: JSON.stringify({ grantee_id: granteeId }),
    }),
  createProfile: (payload: CreateHealthProfile) => request<HealthProfile>('/profiles/', { method: 'POST', body: JSON.stringify(payload) }),
  listRecords: (profileId: string) =>
    request<MedicalRecord[]>(`/profiles/${encodeURIComponent(profileId)}/records/`),
  createMedicalRecord: (profileId: string, payload: CreateMedicalRecord) =>
    request<MedicalRecord>(`/profiles/${encodeURIComponent(profileId)}/records/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listMedicalAttachments: (profileId: string, recordId: string) =>
    request<MedicalRecordAttachment[]>(`/profiles/${encodeURIComponent(profileId)}/records/${encodeURIComponent(recordId)}/attachments/`),
  deleteMedicalAttachment: (profileId: string, attachmentId: string) =>
    request<void>(`/profiles/${encodeURIComponent(profileId)}/attachments/${encodeURIComponent(attachmentId)}/`, { method: "DELETE" }),
  uploadMedicalAttachment: (profileId: string, recordId: string, file: { uri: string; name: string; type: string }) => {
    const body = new FormData();
    body.append('file', { uri: file.uri, name: file.name, type: file.type } as unknown as Blob);
    return request<MedicalRecordAttachment>(
      `/profiles/${encodeURIComponent(profileId)}/records/${encodeURIComponent(recordId)}/attachments/`,
      { method: 'POST', body },
    );
  },
  listVitals: (profileId: string) =>
    request<VitalMeasurement[]>(`/profiles/${encodeURIComponent(profileId)}/vitals/`),
  createVital: (profileId: string, payload: CreateVitalMeasurement) =>
    request<VitalMeasurement>(`/profiles/${encodeURIComponent(profileId)}/vitals/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listMedications: (profileId: string) =>
    request<Medication[]>(`/profiles/${encodeURIComponent(profileId)}/medications/`),
  createMedication: (profileId: string, payload: CreateMedication) =>
    request<Medication>(`/profiles/${encodeURIComponent(profileId)}/medications/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateMedication: (profileId: string, medicationId: string, payload: Partial<CreateMedication>) =>
    request<Medication>(`/profiles/${encodeURIComponent(profileId)}/medications/${encodeURIComponent(medicationId)}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listMedicationDoses: (profileId: string, medicationId: string) =>
    request<MedicationDoseLog[]>(`/profiles/${encodeURIComponent(profileId)}/medications/${encodeURIComponent(medicationId)}/doses/`),
  createMedicationDose: (profileId: string, medicationId: string, payload: CreateMedicationDoseLog) =>
    request<MedicationDoseLog>(`/profiles/${encodeURIComponent(profileId)}/medications/${encodeURIComponent(medicationId)}/doses/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
