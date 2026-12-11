import { KeyRound, Plus, RefreshCw } from 'lucide-react';
import { type FormEvent, useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { Button, ButtonLink } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { FormField, inputClassName, selectClassName } from '@/components/ui/FormControls';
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
  type AdminSupportGrantRead,
  type AdminUserRead,
  ApiError,
  createAdminSupportGrant,
  listAdminOrganizations,
  listAdminSupportGrants,
  listAdminUsers,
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
  const [showGrantForm, setShowGrantForm] = useState(false);
  const [orgs, setOrgs] = useState<AdminOrganizationRead[]>([]);
  const [internalUsers, setInternalUsers] = useState<AdminUserRead[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState('');
  const [selectedUserId, setSelectedUserId] = useState('');
  const [reason, setReason] = useState('');
  const [durationDays, setDurationDays] = useState(14);
  const [creating, setCreating] = useState(false);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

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

  useEffect(() => {
    if (!showGrantForm || (orgs.length > 0 && internalUsers.length > 0)) return;
    const controller = new AbortController();
    Promise.all([
      listAdminOrganizations({ status: 'active' }, controller.signal),
      listAdminUsers({ account_type: 'internal' }, controller.signal),
    ])
      .then(([orgRes, userRes]) => {
        setOrgs(orgRes.items);
        setInternalUsers(userRes.items);
        if (!selectedOrgId && orgRes.items[0]) setSelectedOrgId(orgRes.items[0].id);
        if (!selectedUserId && userRes.items[0]) setSelectedUserId(userRes.items[0].id);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [showGrantForm, orgs.length, internalUsers.length, selectedOrgId, selectedUserId]);

  const handleCreateGrant = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    setCorrelationId(null);
    if (!selectedOrgId || !selectedUserId || reason.trim().length < 5) {
      setError('Select an organization, an internal engineer, and provide a reason (min 5 chars).');
      return;
    }
    setCreating(true);
    try {
      const created = await createAdminSupportGrant({
        organization_id: selectedOrgId,
        internal_user_id: selectedUserId,
        reason: reason.trim(),
        duration_days: durationDays,
      });
      setReason('');
      setShowGrantForm(false);
      setSuccessMsg(
        `Granted ${created.internal_user_display_name} temporary access to ${created.organization_name}.`,
      );
      await load();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId);
      } else {
        setError('Unable to create support grant.');
      }
    } finally {
      setCreating(false);
    }
  };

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
            <Button variant="primary" size="sm" onClick={() => setShowGrantForm((v) => !v)}>
              <Plus className="h-3.5 w-3.5" />
              {showGrantForm ? 'Cancel' : 'Grant Support Access'}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
          </div>
        }
      />

      {error && <ErrorAlert message={error} correlationId={correlationId} />}
      {successMsg && (
        <div
          role="status"
          className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300"
        >
          {successMsg}
        </div>
      )}

      {showGrantForm && (
        <form
          onSubmit={handleCreateGrant}
          className="grid gap-4 rounded-lg border border-zinc-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4 lg:items-end dark:border-zinc-800 dark:bg-zinc-900"
        >
          <FormField label="Target Organization" htmlFor="grant-org">
            <select
              id="grant-org"
              value={selectedOrgId}
              onChange={(e) => setSelectedOrgId(e.target.value)}
              className={selectClassName}
              required
            >
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.slug})
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Internal Engineer" htmlFor="grant-user">
            <select
              id="grant-user"
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
              className={selectClassName}
              required
            >
              {internalUsers.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.display_name} ({u.email})
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Duration (Days)" htmlFor="grant-days">
            <input
              id="grant-days"
              type="number"
              min={1}
              max={90}
              value={durationDays}
              onChange={(e) => setDurationDays(Number(e.target.value) || 14)}
              className={inputClassName}
              required
            />
          </FormField>
          <FormField label="Audit Reason" htmlFor="grant-reason">
            <input
              id="grant-reason"
              type="text"
              minLength={5}
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ticket triage escalation..."
              className={inputClassName}
            />
          </FormField>
          <div className="sm:col-span-2 lg:col-span-4">
            <Button type="submit" variant="primary" size="sm" disabled={creating}>
              {creating ? 'Granting...' : 'Confirm Support Grant'}
            </Button>
          </div>
        </form>
      )}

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
