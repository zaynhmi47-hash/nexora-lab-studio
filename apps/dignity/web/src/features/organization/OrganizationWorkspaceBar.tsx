import { useOrganization } from '../../state/organization/OrganizationContext';

export function OrganizationWorkspaceBar() {
  const {
    organizations, organization, membership, status, membershipStatus,
    error, membershipError, refresh, selectOrganization,
  } = useOrganization();

  return (
    <section className="mx-4 mt-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:mx-6 lg:mx-8" aria-label="Institution workspace">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Institution workspace</p>
          <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
            {organization?.name ?? (status === 'loading' ? 'Loading organizations…' : 'No organization selected')}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400" role="status">
            {membershipStatus === 'ready' && membership
              ? `Verified active membership · ${membership.role}`
              : membershipStatus === 'loading'
                ? 'Verifying membership with Nexora…'
                : membershipError || error || (status === 'ready' && organizations.length === 0
                  ? 'This account has no organization membership. Institutional features remain unavailable.'
                  : 'Organization access has not been verified.')}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="sr-only" htmlFor="dignity-organization-select">Select organization</label>
          <select
            id="dignity-organization-select"
            className="max-w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            value={organization?.id ?? ''}
            onChange={(event) => selectOrganization(event.target.value)}
            disabled={status !== 'ready' || organizations.length === 0}
          >
            {organizations.length === 0 && <option value="">No organizations available</option>}
            {organizations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          <button
            type="button"
            onClick={() => void refresh()}
            disabled={status === 'loading'}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200"
          >
            Refresh
          </button>
        </div>
      </div>
    </section>
  );
}
