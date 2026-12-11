import { Building2, RefreshCw, Search } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { Button, ButtonLink } from '@/components/ui/Button';
import { inputClassName, selectClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert } from '@/components/ui/StatePanel';
import {
  TableContainer,
  tableBodyClassName,
  tableHeadClassName,
  tableHeaderCellClassName,
  tableRowClassName,
} from '@/components/ui/Table';
import {
  type AdminOrganizationRead,
  ApiError,
  listAdminOrganizations,
} from '@/lib/apiClient';

function orgStatusTone(status: AdminOrganizationRead['status']) {
  if (status === 'active') return 'success';
  if (status === 'suspended') return 'warning';
  return 'danger';
}

export function AdminOrganizationsPage() {
  const [items, setItems] = useState<AdminOrganizationRead[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState<AdminOrganizationRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setCorrelationId(null);
      try {
        const res = await listAdminOrganizations(
          {
            ...(search.trim() ? { search: search.trim() } : {}),
            ...(statusFilter ? { status: statusFilter } : {}),
          },
          signal,
        );
        setItems(res.items);
        setTotal(res.total);
      } catch (err) {
        if ((err as Error).name === 'AbortError') return;
        if (err instanceof ApiError) {
          setError(err.message);
          setCorrelationId(err.correlationId);
        } else {
          setError('Unable to load organizations.');
        }
      } finally {
        setLoading(false);
      }
    },
    [search, statusFilter],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Organization Management"
        description="Inspect tenant organizations, lifecycle status, active customer memberships, and active internal grants."
        actions={
          <div className="flex items-center gap-2">
            <ButtonLink to="/internal/admin" variant="ghost" size="sm">
              Admin Overview
            </ButtonLink>
            <Button variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
          </div>
        }
      />

      {error && <ErrorAlert message={error} correlationId={correlationId} />}

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            aria-label="Search organizations"
            placeholder="Search by name or slug..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClassName} pl-9`}
          />
        </div>
        <select
          aria-label="Filter by organization status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={`${selectClassName} w-auto min-w-[150px]`}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
          <option value="disabled">Disabled</option>
        </select>
        <span className="text-xs text-slate-500 dark:text-slate-400">{total} organization(s)</span>
      </div>

      {!loading && items.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No organizations matched"
          description="Adjust your search query or status filter to view registered tenant organizations."
        />
      ) : (
        <TableContainer>
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className={tableHeadClassName}>
                <th className={tableHeaderCellClassName}>Organization</th>
                <th className={tableHeaderCellClassName}>Slug</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Active Members</th>
                <th className={tableHeaderCellClassName}>Active Grants</th>
                <th className={tableHeaderCellClassName}>Created</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {items.map((org) => (
                <tr
                  key={org.id}
                  className={`${tableRowClassName} cursor-pointer`}
                  onClick={() => setSelected(org)}
                >
                  <td className="px-4 py-3 font-medium text-slate-950 dark:text-slate-100">
                    {org.name}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-600 dark:text-slate-300">
                    {org.slug}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={orgStatusTone(org.status)}>{org.status}</Badge>
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-700 dark:text-slate-300">
                    {org.active_member_count}
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-700 dark:text-slate-300">
                    {org.active_grant_count}
                  </td>
                  <td className="px-4 py-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    {new Date(org.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableContainer>
      )}

      {selected && (
        <section className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-950 dark:text-slate-50">
                {selected.name}
              </h2>
              <p className="mt-0.5 font-mono text-xs text-slate-500 dark:text-slate-400">
                {selected.id} · {selected.slug}
              </p>
            </div>
            <Button variant="ghost" size="xs" onClick={() => setSelected(null)}>
              Close
            </Button>
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Status</dt>
              <dd className="mt-1">
                <Badge tone={orgStatusTone(selected.status)}>{selected.status}</Badge>
              </dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Active Members</dt>
              <dd className="mt-1 font-medium tabular-nums text-slate-900 dark:text-slate-100">
                {selected.active_member_count}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Active Support Grants</dt>
              <dd className="mt-1 font-medium tabular-nums text-slate-900 dark:text-slate-100">
                {selected.active_grant_count}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Last Updated</dt>
              <dd className="mt-1 tabular-nums text-slate-900 dark:text-slate-100">
                {new Date(selected.updated_at).toLocaleString()}
              </dd>
            </div>
          </dl>
        </section>
      )}
    </div>
  );
}
