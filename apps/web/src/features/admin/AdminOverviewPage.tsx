import { Activity, Building2, KeyRound, RefreshCw, ShieldCheck, Users } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { Badge } from '@/components/Badge';
import { Panel } from '@/components/Panel';
import { Button } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert } from '@/components/ui/StatePanel';
import { ApiError, type AdminOverviewResponse, getAdminOverview } from '@/lib/apiClient';

function dependencyTone(status: AdminOverviewResponse['database_status']) {
  if (status === 'ok') return 'success';
  if (status === 'not_configured') return 'warning';
  return 'danger';
}

export function AdminOverviewPage() {
  const [data, setData] = useState<AdminOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    setCorrelationId(null);
    try {
      const res = await getAdminOverview(signal);
      setData(res);
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId);
      } else {
        setError('Unable to load platform administration overview.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Administration"
        description="Global tenant directory, identity governance, internal support grants, and platform operational health."
        actions={
          <Button variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
        }
      />

      {error && <ErrorAlert message={error} correlationId={correlationId} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
            <span>Organizations</span>
            <Building2 className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-950 dark:text-slate-50">
            {loading ? '—' : (data?.organization_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Registered tenant organizations
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
            <span>Users</span>
            <Users className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-950 dark:text-slate-50">
            {loading ? '—' : (data?.user_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Internal staff &amp; customer accounts
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
            <span>Active Memberships</span>
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-950 dark:text-slate-50">
            {loading ? '—' : (data?.active_membership_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Organization-scoped customer roles
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
            <span>Active Support Grants</span>
            <KeyRound className="h-4 w-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-950 dark:text-slate-50">
            {loading ? '—' : (data?.active_support_grant_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Time-bounded internal PSE access
          </p>
        </div>
      </div>

      <Panel
        title="Platform Operational Status"
        description="Real-time dependency availability reported by backend health checks."
      >
        <div className="flex flex-wrap items-center gap-6 text-xs">
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-700 dark:text-slate-300">PostgreSQL:</span>
            {data ? (
              <Badge tone={dependencyTone(data.database_status)}>{data.database_status}</Badge>
            ) : (
              <Badge tone="neutral">Unknown</Badge>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-700 dark:text-slate-300">
              Attachment Storage:
            </span>
            {data ? (
              <Badge tone={dependencyTone(data.storage_status)}>{data.storage_status}</Badge>
            ) : (
              <Badge tone="neutral">Unknown</Badge>
            )}
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Link
          to="/internal/admin/organizations"
          className="rounded-lg border border-slate-200 bg-white p-5 transition-colors hover:border-slate-300 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/50"
        >
          <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-950 dark:text-slate-50">
            <Building2 className="h-4 w-4 text-slate-600 dark:text-slate-400" />
            Organization Management
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Browse customer organizations, filter by status, and inspect active member and grant
            counts.
          </p>
        </Link>

        <Link
          to="/internal/admin/users"
          className="rounded-lg border border-slate-200 bg-white p-5 transition-colors hover:border-slate-300 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/50"
        >
          <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-950 dark:text-slate-50">
            <Users className="h-4 w-4 text-slate-600 dark:text-slate-400" />
            User Management
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Inspect user accounts, global internal roles, and organization-scoped memberships.
          </p>
        </Link>

        <Link
          to="/internal/admin/support-grants"
          className="rounded-lg border border-slate-200 bg-white p-5 transition-colors hover:border-slate-300 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/50"
        >
          <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-950 dark:text-slate-50">
            <KeyRound className="h-4 w-4 text-slate-600 dark:text-slate-400" />
            Support Grant Management
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Audit active, expired, and revoked internal support grants and revoke active access.
          </p>
        </Link>

        <Link
          to="/internal/operations"
          className="rounded-lg border border-slate-200 bg-white p-5 transition-colors hover:border-slate-300 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/50"
        >
          <div className="flex items-center gap-2.5 text-sm font-semibold text-slate-950 dark:text-slate-50">
            <Activity className="h-4 w-4 text-slate-600 dark:text-slate-400" />
            Operations Dashboard
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Monitor worker heartbeats, notification outbox queues, SLA scheduler backlog, and
            configuration posture.
          </p>
        </Link>
      </div>
    </div>
  );
}
