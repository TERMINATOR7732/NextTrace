import { RefreshCw, Search, Users } from 'lucide-react';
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
import { type AdminUserRead, ApiError, listAdminUsers } from '@/lib/apiClient';

function accountStatusTone(status: AdminUserRead['status']) {
  if (status === 'active') return 'success';
  if (status === 'suspended') return 'warning';
  return 'danger';
}

export function AdminUsersPage() {
  const [items, setItems] = useState<AdminUserRead[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [accountType, setAccountType] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setCorrelationId(null);
      try {
        const res = await listAdminUsers(
          {
            ...(search.trim() ? { search: search.trim() } : {}),
            ...(accountType ? { account_type: accountType } : {}),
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
          setError('Unable to load user directory.');
        }
      } finally {
        setLoading(false);
      }
    },
    [search, accountType],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Management"
        description="Inspect platform identities, account lifecycle statuses, global internal roles, and organization-scoped memberships."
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
            aria-label="Search users"
            placeholder="Search by email or display name..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputClassName} pl-9`}
          />
        </div>
        <select
          aria-label="Filter by account type"
          value={accountType}
          onChange={(e) => setAccountType(e.target.value)}
          className={`${selectClassName} w-auto min-w-[160px]`}
        >
          <option value="">All account types</option>
          <option value="internal">Internal Staff</option>
          <option value="customer">Customer</option>
        </select>
        <span className="text-xs text-slate-500 dark:text-slate-400">{total} user(s)</span>
      </div>

      {!loading && items.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No users matched"
          description="Adjust your search query or account type filter."
        />
      ) : (
        <TableContainer>
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className={tableHeadClassName}>
                <th className={tableHeaderCellClassName}>User</th>
                <th className={tableHeaderCellClassName}>Account Type</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Global Roles</th>
                <th className={tableHeaderCellClassName}>Organization Memberships</th>
                <th className={tableHeaderCellClassName}>Created</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {items.map((u) => (
                <tr key={u.id} className={tableRowClassName}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-950 dark:text-slate-100">
                      {u.display_name}
                    </div>
                    <div className="font-mono text-xs text-slate-500 dark:text-slate-400">
                      {u.email}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone="neutral">{u.account_type}</Badge>
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={accountStatusTone(u.status)}>{u.status}</Badge>
                  </td>
                  <td className="px-4 py-3">
                    {u.global_roles.length === 0 ? (
                      <span className="text-xs text-slate-400 dark:text-slate-500">None</span>
                    ) : (
                      <div className="flex flex-wrap gap-1">
                        {u.global_roles.map((r) => (
                          <Badge key={r} tone="neutral">
                            {r}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {u.memberships.length === 0 ? (
                      <span className="text-xs text-slate-400 dark:text-slate-500">None</span>
                    ) : (
                      <div className="space-y-1">
                        {u.memberships.map((m) => (
                          <div key={m.organization_id} className="text-xs">
                            <span className="font-medium text-slate-800 dark:text-slate-200">
                              {m.organization_name}
                            </span>{' '}
                            <span className="font-mono text-slate-500 dark:text-slate-400">
                              ({m.role_key} · {m.status})
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    {new Date(u.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableContainer>
      )}
    </div>
  );
}
