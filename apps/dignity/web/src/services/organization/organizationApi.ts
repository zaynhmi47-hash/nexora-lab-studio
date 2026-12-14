import { getFirebaseWebIdToken } from '../auth/firebaseWebAuth';

export interface Organization {
  id: string;
  name: string;
  slug: string;
  status: string;
}

export interface OrganizationMembership {
  id: string;
  organization_id: string;
  role: string;
  status: 'active' | 'suspended' | 'revoked';
}

interface ApiEnvelope<T> {
  data?: T;
  error?: { message?: string };
}

function getApiBaseUrl() {
  const value = import.meta.env.VITE_NEXORA_API_BASE_URL?.trim().replace(/\/$/, '');
  if (!value) throw new Error('VITE_NEXORA_API_BASE_URL is not configured.');
  return value;
}

async function request<T>(path: string): Promise<T> {
  const token = await getFirebaseWebIdToken();
  if (!token) throw new Error('A valid Firebase session is required.');
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: 'GET',
    headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
  });
  const payload = await response.json().catch(() => ({})) as ApiEnvelope<T>;
  if (!response.ok) {
    throw new Error(payload.error?.message || (response.status === 403
      ? 'You do not have active access to this organization.'
      : `Organization request failed (HTTP ${response.status}).`));
  }
  if (!('data' in payload)) throw new Error('The organization API returned an invalid response.');
  return payload.data as T;
}

export const organizationApi = {
  list: () => request<Organization[]>('/api/v1/organizations/'),
  membership: (organizationId: string) =>
    request<OrganizationMembership>(`/api/v1/organizations/${encodeURIComponent(organizationId)}/membership/`),
};
