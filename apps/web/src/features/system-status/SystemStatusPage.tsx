import { RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { Badge } from '@/components/Badge';
import { Panel } from '@/components/Panel';
import {
  type ApiProbeResult,
  type HealthPayload,
  type ReadinessPayload,
  fetchHealth,
  fetchReadiness,
} from '@/lib/apiClient';
import { appEnv } from '@/lib/env';

interface ProbeState {
  loading: boolean;
  health: ApiProbeResult<HealthPayload> | null;
  readiness: ApiProbeResult<ReadinessPayload> | null;
}

export function SystemStatusPage() {
  const [state, setState] = useState<ProbeState>({
    loading: true,
    health: null,
    readiness: null,
  });

  const runChecks = useCallback(async (signal?: AbortSignal) => {
    setState((prev) => ({ ...prev, loading: true }));
    try {
      const [health, readiness] = await Promise.all([fetchHealth(signal), fetchReadiness(signal)]);
      setState({ loading: false, health, readiness });
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return;
      }
      setState((prev) => ({ ...prev, loading: false }));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void runChecks(controller.signal);
    return () => controller.abort();
  }, [runChecks]);

  const dbStatus = state.readiness?.data?.dependencies.database.status ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-zinc-950">System Status</h1>
          <p className="mt-1 text-sm text-zinc-600">
            Live probe of FastAPI foundation endpoints at{' '}
            <code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-xs text-zinc-800">
              {appEnv.apiBaseUrl}
            </code>
            .
          </p>
        </div>

        <button
          type="button"
          onClick={() => void runChecks()}
          disabled={state.loading}
          className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-900 hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 text-zinc-600 ${state.loading ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          {state.loading ? 'Checking...' : 'Refresh Checks'}
        </button>
      </div>

      <Panel
        title="Backend Probe Results"
        description="Health validates API process liveness; Readiness validates PostgreSQL connectivity."
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-zinc-200 text-zinc-500">
                <th className="py-2 pr-4 font-medium">Endpoint</th>
                <th className="py-2 pr-4 font-medium">HTTP Status</th>
                <th className="py-2 pr-4 font-medium">Reported State</th>
                <th className="py-2 font-medium">Correlation ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              <tr>
                <td className="py-3 pr-4 font-mono text-zinc-900">GET /api/v1/health</td>
                <td className="py-3 pr-4 font-mono tabular-nums text-zinc-700">
                  {state.health?.httpStatus ?? '—'}
                </td>
                <td className="py-3 pr-4">
                  {state.loading && !state.health ? (
                    <Badge tone="neutral">Probing</Badge>
                  ) : state.health?.ok ? (
                    <Badge tone="success">{state.health.data?.status ?? 'ok'}</Badge>
                  ) : (
                    <Badge tone="danger">
                      {state.health?.errorMessage ?? 'Unavailable'}
                    </Badge>
                  )}
                </td>
                <td className="py-3 font-mono text-zinc-600">
                  {state.health?.correlationId ?? '—'}
                </td>
              </tr>

              <tr>
                <td className="py-3 pr-4 font-mono text-zinc-900">GET /api/v1/ready</td>
                <td className="py-3 pr-4 font-mono tabular-nums text-zinc-700">
                  {state.readiness?.httpStatus ?? '—'}
                </td>
                <td className="py-3 pr-4">
                  {state.loading && !state.readiness ? (
                    <Badge tone="neutral">Probing</Badge>
                  ) : state.readiness?.ok ? (
                    <Badge tone="success">ready (db: {dbStatus ?? 'ok'})</Badge>
                  ) : dbStatus ? (
                    <Badge tone="warning">not_ready (db: {dbStatus})</Badge>
                  ) : (
                    <Badge tone="danger">
                      {state.readiness?.errorMessage ?? 'Unavailable'}
                    </Badge>
                  )}
                </td>
                <td className="py-3 font-mono text-zinc-600">
                  {state.readiness?.correlationId ?? '—'}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
