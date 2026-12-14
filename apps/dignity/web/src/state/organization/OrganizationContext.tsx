import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useAuth } from '../auth/AuthContext';
import {
  organizationApi,
  type Organization,
  type OrganizationMembership,
} from '../../services/organization/organizationApi';

type LoadStatus = 'idle' | 'loading' | 'ready' | 'error';

interface OrganizationContextValue {
  organizations: Organization[];
  organization: Organization | null;
  membership: OrganizationMembership | null;
  status: LoadStatus;
  membershipStatus: LoadStatus;
  error: string | null;
  membershipError: string | null;
  refresh: () => Promise<void>;
  selectOrganization: (organizationId: string) => void;
}

const OrganizationContext = createContext<OrganizationContextValue | undefined>(undefined);

export function OrganizationProvider({ children }: { children: ReactNode }) {
  const { state } = useAuth();
  const identityId = state.user?.id ?? null;
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<string | null>(null);
  const [membership, setMembership] = useState<OrganizationMembership | null>(null);
  const [status, setStatus] = useState<LoadStatus>('idle');
  const [membershipStatus, setMembershipStatus] = useState<LoadStatus>('idle');
  const [error, setError] = useState<string | null>(null);
  const [membershipError, setMembershipError] = useState<string | null>(null);
  const listGeneration = useRef(0);
  const membershipGeneration = useRef(0);
  const lastIdentity = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    const generation = ++listGeneration.current;
    const identityChanged = lastIdentity.current !== identityId;
    lastIdentity.current = state.isAuthenticated ? identityId : null;

    if (!state.isAuthenticated || !identityId) {
      membershipGeneration.current += 1;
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
      membershipGeneration.current += 1;
      setOrganizations([]);
      setSelectedOrganizationId(null);
      setMembership(null);
      setMembershipStatus('idle');
      setMembershipError(null);
    }

    setStatus('loading');
    setError(null);
    try {
      const result = await organizationApi.list();
      if (generation !== listGeneration.current) return;
      const available = Array.isArray(result) ? result : [];
      setOrganizations(available);
      setSelectedOrganizationId((current) =>
        current && available.some((item) => item.id === current)
          ? current
          : available[0]?.id ?? null,
      );
      setStatus('ready');
    } catch (cause) {
      if (generation !== listGeneration.current) return;
      setOrganizations([]);
      setSelectedOrganizationId(null);
      setMembership(null);
      setStatus('error');
      setError(cause instanceof Error ? cause.message : 'Unable to load organizations.');
    }
  }, [identityId, state.isAuthenticated]);

  useEffect(() => {
    if (state.isLoading) return;
    void refresh();
    return () => {
      listGeneration.current += 1;
      membershipGeneration.current += 1;
    };
  }, [refresh, state.isLoading]);

  useEffect(() => {
    const generation = ++membershipGeneration.current;
    if (!state.isAuthenticated || !selectedOrganizationId) {
      setMembership(null);
      setMembershipStatus('idle');
      setMembershipError(null);
      return;
    }

    setMembership(null);
    setMembershipStatus('loading');
    setMembershipError(null);
    void organizationApi.membership(selectedOrganizationId).then((result) => {
      if (generation !== membershipGeneration.current) return;
      if (result.organization_id !== selectedOrganizationId || result.status !== 'active') {
        setMembership(null);
        setMembershipStatus('error');
        setMembershipError('Membership is not active for the selected organization.');
        return;
      }
      setMembership(result);
      setMembershipStatus('ready');
    }).catch((cause: unknown) => {
      if (generation !== membershipGeneration.current) return;
      setMembership(null);
      setMembershipStatus('error');
      setMembershipError(cause instanceof Error ? cause.message : 'Unable to verify organization membership.');
    });

    return () => {
      membershipGeneration.current += 1;
    };
  }, [selectedOrganizationId, state.isAuthenticated, identityId]);

  const selectOrganization = useCallback((organizationId: string) => {
    if (organizations.some((item) => item.id === organizationId)) {
      setSelectedOrganizationId(organizationId);
    }
  }, [organizations]);

  const organization = organizations.find((item) => item.id === selectedOrganizationId) ?? null;
  const value = useMemo(() => ({
    organizations, organization, membership, status, membershipStatus,
    error, membershipError, refresh, selectOrganization,
  }), [organizations, organization, membership, status, membershipStatus, error, membershipError, refresh, selectOrganization]);

  return <OrganizationContext.Provider value={value}>{children}</OrganizationContext.Provider>;
}

export function useOrganization() {
  const context = useContext(OrganizationContext);
  if (!context) throw new Error('useOrganization must be used within OrganizationProvider.');
  return context;
}

export function roleFromMembership(role: string | undefined): 'learner' | 'instructor' | 'organization' | 'administrator' {
  const normalized = role?.trim().toLowerCase().replace(/[\s-]+/g, '_');
  if (normalized === 'instructor' || normalized === 'teacher' || normalized === 'lecturer') return 'instructor';
  if (normalized === 'organization' || normalized === 'organization_manager') return 'organization';
  if (normalized === 'admin' || normalized === 'administrator' || normalized === 'organization_admin') return 'administrator';
  return 'learner';
}
