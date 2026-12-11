import { Activity, Database, HardDrive, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/Badge';
import { Panel } from '@/components/Panel';
import { Button, ButtonLink } from '@/components/ui/Button';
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
  ApiError,
  type DependencyState,
  type OperationalHealthResponse,
  getOperationalHealth,
} from '@/lib/apiClient';

function depTone(state: DependencyState) {
  if (state === 'ok') return 'success';
  if (state === 'not_configured') return 'warning';
  return 'danger';
}

function workerTone(status: string, isStale: boolean) {
  if (isStale || status === 'degraded') return 'danger';
  if (status === 'running') return 'success';
  if (status === 'starting' || status === 'stopping') return 'warning';
  return 'neutral';
}

export function OperationsDashboardPage() {
  const [data, setData] = useState<OperationalHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    setCorrelationId(null);
    try {
      const res = await getOperationalHealth(signal);
      setData(res);
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      if (err instanceof ApiError) {
        setError(err.message);
        setCorrelationId(err.correlationId);
      } else {
        setError('Unable to load platform operational diagnostics.');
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
        title="Operations Dashboard"
        description="Live backend dependency health, worker heartbeats, notification outbox status, SLA backlog, and non-secret security posture."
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

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
                <span>Runtime Environment</span>
                <Activity className="h-4 w-4" />
              </div>
              <p className="mt-2 font-mono text-lg font-semibold text-slate-950 dark:text-slate-50">
                {data.environment}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Service: {data.service}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
                <span>PostgreSQL Database</span>
                <Database className="h-4 w-4" />
              </div>
              <div className="mt-2">
                <Badge tone={depTone(data.database.status)}>{data.database.status}</Badge>
              </div>
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Verified via SELECT 1 readiness probe
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
                <span>Attachment Storage ({data.storage.provider})</span>
                <HardDrive className="h-4 w-4" />
              </div>
              <div className="mt-2">
                <Badge tone={depTone(data.storage.status)}>{data.storage.status}</Badge>
              </div>
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Configured provider availability
              </p>
            </div>
          </div>

          <Panel
            title="Background Workers"
            description="Persistent worker heartbeats from worker_heartbeats."
          >
            {data.workers.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No worker heartbeats recorded yet. Start notification_worker or sla_scheduler to
                report heartbeats.
              </p>
            ) : (
              <TableContainer>
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className={tableHeadClassName}>
                      <th className={tableHeaderCellClassName}>Worker</th>
                      <th className={tableHeaderCellClassName}>Status</th>
                      <th className={tableHeaderCellClassName}>Heartbeat Age</th>
                      <th className={tableHeaderCellClassName}>Last Success</th>
                      <th className={tableHeaderCellClassName}>Failures</th>
                      <th className={tableHeaderCellClassName}>Last Error Code</th>
                    </tr>
                  </thead>
                  <tbody className={tableBodyClassName}>
                    {data.workers.map((w) => (
                      <tr key={w.worker_name} className={tableRowClassName}>
                        <td className="px-4 py-3">
                          <div className="font-mono text-xs font-medium text-slate-950 dark:text-slate-100">
                            {w.worker_name}
                          </div>
                          <div className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                            {w.worker_instance_id} · v{w.worker_version}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={workerTone(w.status, w.is_stale)}>
                            {w.is_stale ? `${w.status} (stale)` : w.status}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 tabular-nums text-xs text-slate-700 dark:text-slate-300">
                          {w.heartbeat_age_seconds}s
                        </td>
                        <td className="px-4 py-3 tabular-nums text-xs text-slate-500 dark:text-slate-400">
                          {w.last_success_at ? new Date(w.last_success_at).toLocaleString() : '—'}
                        </td>
                        <td className="px-4 py-3 tabular-nums text-xs text-slate-700 dark:text-slate-300">
                          {w.consecutive_failures}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-slate-600 dark:text-slate-300">
                          {w.last_error_code ?? '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableContainer>
            )}
          </Panel>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Panel
              title="Notification Outbox Queue"
              description="Transactional outbox delivery counts."
            >
              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Pending</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {data.notifications_queue.pending_count}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Processing</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {data.notifications_queue.processing_count}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Delivered</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {data.notifications_queue.delivered_count}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Failed / Expired Leases</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {data.notifications_queue.failed_count} /{' '}
                    {data.notifications_queue.expired_lease_count}
                  </dd>
                </div>
              </dl>
            </Panel>

            <Panel
              title="SLA Scheduler Backlog"
              description="Active clocks, breaches, and unacknowledged escalations."
            >
              <dl className="grid grid-cols-3 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Active Clocks</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {data.sla_scheduler.active_instances}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Breached</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                    {data.sla_scheduler.breached_instances}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Unacked Escalations</dt>
                  <dd className="mt-1 text-base font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                    {data.sla_scheduler.unacknowledged_escalations}
                  </dd>
                </div>
              </dl>
            </Panel>
          </div>

          <Panel
            title="Configuration Posture"
            description="Non-secret security posture flags (credentials and URLs are never exposed)."
          >
            <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3 lg:grid-cols-4">
              {Object.entries(data.config_posture).map(([key, val]) => (
                <div
                  key={key}
                  className="rounded border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-slate-800/50"
                >
                  <div className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                    {key}
                  </div>
                  <div className="mt-0.5 font-mono font-medium text-slate-900 dark:text-slate-100">
                    {String(val)}
                  </div>
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
