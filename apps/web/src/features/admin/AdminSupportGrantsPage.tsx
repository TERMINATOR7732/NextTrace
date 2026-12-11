import { KeyRound, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { Button, ButtonLink } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { selectClassName } from '@/components/ui/FormControls';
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
  type AdminSupportGrantRead,
  ApiError,
  listAdminSupportGrants,
  revokeAdminSupportGrant,
} from '@/lib/apiClient';

function grantTone(status: AdminSupportGrantRead['status']) {
  if (status === 'active') return 'success';
  if (status === 'expired') return 'warning';
  return 'danger';
}

export function AdminSupportGrantsPage() {
  const [items, setItems] = useState<AdminSupportGrantRead[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [confirmGrant, setConfirmGrant] = useState<AdminSupportGrantRead | null>(null);
  const [revoking, setRevoking] = useState(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setCorrelationId(null);
      try {
        const res = await listAdminSupportGrants(
          statusFilter ? { status: statusFilter } : undefined,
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
          setError('Unable to load support grants.');
        }
      } finally {
        setLoading(false);
      }
    },
    [statusFilter],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const handleConfirmRevoke = async () => {
    if (!confirmGrant) return;
    setRevoking(true);
    setError(null);
    try {
      await revokeAdminSupportGrant(confirmGrant.id);
      setConfirmGrant(null);
      await load();
    } catch (err) {
      setConfirmGrant(null);
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId);
      } else {
        setError('Failed to revoke support access grant.');
      }
    } finally {
      setRevoking(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Support Grant Management"
        description="Explicit, time-bounded internal support grants authorize engineers to investigate one specific customer organization. Self-granting is prohibited by backend constraints."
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

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <select
          aria-label="Filter grants by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={`${selectClassName} w-auto min-w-[160px]`}
        >
          <option value="">All grant states</option>
          <option value="active">Active</option>
          <option value="expired">Expired</option>
          <option value="revoked">Revoked</option>
        </select>
        <span className="text-xs text-slate-500 dark:text-slate-400">{total} grant(s)</span>
      </div>

      {!loading && items.length === 0 ? (
        <EmptyState
          icon={KeyRound}
          title="No support grants found"
          description="No internal support access grants matched the selected status filter."
        />
      ) : (
        <TableContainer>
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className={tableHeadClassName}>
                <th className={tableHeaderCellClassName}>Organization</th>
                <th className={tableHeaderCellClassName}>Recipient PSE</th>
                <th className={tableHeaderCellClassName}>Granted By</th>
                <th className={tableHeaderCellClassName}>Reason &amp; Scope</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Expires</th>
                <th className={tableHeaderCellClassName}>Action</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {items.map((g) => (
                <tr key={g.id} className={tableRowClassName}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-950 dark:text-slate-100">
                      {g.organization_name}
                    </div>
                    <div className="font-mono text-xs text-slate-500 dark:text-slate-400">
                      {g.organization_slug}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900 dark:text-slate-100">
                      {g.internal_user_display_name}
                    </div>
                    <div className="font-mono text-xs text-slate-500 dark:text-slate-400">
                      {g.internal_user_email}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-700 dark:text-slate-300">
                    {g.granted_by_display_name}
                  </td>
                  <td className="max-w-xs px-4 py-3 text-xs text-slate-700 dark:text-slate-300">
                    {g.reason}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={grantTone(g.status)}>{g.status}</Badge>
                  </td>
                  <td className="px-4 py-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    {new Date(g.expires_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    {g.status === 'active' ? (
                      <Button
                        variant="destructive"
                        size="xs"
                        onClick={() => setConfirmGrant(g)}
                      >
                        Revoke
                      </Button>
                    ) : (
                      <span className="text-xs text-slate-400 dark:text-slate-500">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableContainer>
      )}

      <ConfirmDialog
        open={confirmGrant !== null}
        title="Revoke Support Access Grant"
        description={
          confirmGrant
            ? `Immediately revoke ${confirmGrant.internal_user_display_name}'s support access to ${confirmGrant.organization_name}? Active investigation access will terminate on the next request.`
            : ''
        }
        confirmLabel="Revoke Grant"
        destructive
        busy={revoking}
        onConfirm={() => void handleConfirmRevoke()}
        onCancel={() => setConfirmGrant(null)}
      />
    </div>
  );
}
