import { createContext, PropsWithChildren, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from '@/lib/auth';
import { useNexoraApi } from '@/lib/api/NexoraApiProvider';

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

export type OrganizationLoadStatus = 'idle' | 'loading' | 'ready' | 'error';
export type MembershipLoadStatus = 'idle' | 'loading' | 'ready' | 'error';

interface OrganizationContextValue {
  organizations: Organization[];
  organization: Organization | null;
  membership: OrganizationMembership | null;
  selectedOrganizationId: string | null;
  status: OrganizationLoadStatus;
  membershipStatus: MembershipLoadStatus;
  error: string | null;
  membershipError: string | null;
  selectOrganization(id: string): void;
  refresh(): Promise<void>;
}

const OrganizationContext = createContext<OrganizationContextValue>({
  organizations: [],
  organization: null,
  membership: null,
  selectedOrganizationId: null,
  status: 'idle',
  membershipStatus: 'idle',
  error: null,
  membershipError: null,
  selectOrganization() {},
  async refresh() {},
});

export function OrganizationProvider({ children }: PropsWithChildren) {
  const { status: authStatus, identity } = useAuth();
  const identityId = identity?.id ?? null;
  const api = useNexoraApi();
  const requestVersion = useRef(0);
  const membershipRequestVersion = useRef(0);
  const lastIdentityId = useRef<string | null>(null);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<string | null>(null);
  const [membership, setMembership] = useState<OrganizationMembership | null>(null);
  const [status, setStatus] = useState<OrganizationLoadStatus>('idle');
  const [membershipStatus, setMembershipStatus] = useState<MembershipLoadStatus>('idle');
  const [error, setError] = useState<string | null>(null);
  const [membershipError, setMembershipError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const requestId = ++requestVersion.current;
    const identityChanged = lastIdentityId.current !== identityId;
    lastIdentityId.current = authStatus === 'signed_in' ? identityId : null;
    if (authStatus !== 'signed_in') {
      membershipRequestVersion.current += 1;
      setOrganizations([]);
      setSelectedOrganizationId(null);
      setMembership(null);
      setStatus('idle');
      setMembershipStatus('idle');
      setError(null);
      setMembershipError(null);
      return;
    }

    if (identityChanged) {
      membershipRequestVersion.current += 1;
      setOrganizations([]);
      setSelectedOrganizationId(null);
      setMembership(null);
      setMembershipStatus('idle');
    }
    setStatus('loading');
    setError(null);
    try {
      const response = await api.request<Organization[]>('/api/v1/organizations/');
      if (requestId !== requestVersion.current) return;

      const nextOrganizations = Array.isArray(response.data) ? response.data : [];
      setOrganizations(nextOrganizations);
      setSelectedOrganizationId((current) =>
        current && nextOrganizations.some((item) => item.id === current)
          ? current
          : nextOrganizations[0]?.id ?? null,
      );
      setStatus('ready');
    } catch (cause) {
      if (requestId !== requestVersion.current) return;
      setOrganizations([]);
      setSelectedOrganizationId(null);
      setMembership(null);
      setError(cause instanceof Error ? cause.message : 'Unable to load organizations.');
      setStatus('error');
    }
  }, [api, authStatus, identityId]);

  useEffect(() => {
    void refresh();
    return () => {
      requestVersion.current += 1;
      membershipRequestVersion.current += 1;
    };
  }, [refresh]);

  useEffect(() => {
    const requestId = ++membershipRequestVersion.current;
    if (authStatus !== 'signed_in' || !selectedOrganizationId) {
      setMembership(null);
      setMembershipStatus('idle');
      setMembershipError(null);
      return;
    }

    setMembership(null);
    setMembershipStatus('loading');
    setMembershipError(null);
    void api.request<OrganizationMembership>(
      `/api/v1/organizations/${selectedOrganizationId}/membership/`,
    ).then((response) => {
      if (requestId !== membershipRequestVersion.current) return;
      const nextMembership = response.data;
      if (
        nextMembership.organization_id !== selectedOrganizationId ||
        nextMembership.status !== 'active'
      ) {
        setMembership(null);
        setMembershipStatus('error');
        setMembershipError('Membership is not active for the selected organization.');
        return;
      }
      setMembership(nextMembership);
      setMembershipStatus('ready');
    }).catch((cause: unknown) => {
      if (requestId !== membershipRequestVersion.current) return;
      setMembership(null);
      setMembershipStatus('error');
      setMembershipError(cause instanceof Error ? cause.message : 'Unable to verify organization membership.');
    });

    return () => {
      membershipRequestVersion.current += 1;
    };
  }, [api, authStatus, selectedOrganizationId]);

  const selectOrganization = useCallback((id: string) => {
    if (organizations.some((organization) => organization.id === id)) {
      setSelectedOrganizationId(id);
    }
  }, [organizations]);

  const organization = organizations.find((item) => item.id === selectedOrganizationId) ?? null;
  const value = useMemo<OrganizationContextValue>(() => ({
    organizations,
    organization,
    membership,
    selectedOrganizationId,
    status,
    membershipStatus,
    error,
    membershipError,
    selectOrganization,
    refresh,
  }), [
    organizations, organization, membership, selectedOrganizationId, status,
    membershipStatus, error, membershipError, selectOrganization, refresh,
  ]);

  return <OrganizationContext.Provider value={value}>{children}</OrganizationContext.Provider>;
}

export function useOrganization() {
  return useContext(OrganizationContext);
}
