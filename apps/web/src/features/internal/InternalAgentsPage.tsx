import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Cpu, KeyRound, RefreshCw, ShieldAlert } from 'lucide-react';

import {
  type AgentDeviceRead,
  type AgentEnrollmentCodeCreateResponse,
  ApiError,
  createAgentEnrollmentCode,
  listAgentDevices,
  revokeAgentDevice,
} from '@/lib/apiClient';

function formatTimestamp(value: string | null): string {
  if (!value) {
    return 'Never';
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function InternalAgentsPage() {
  const [devices, setDevices] = useState<AgentDeviceRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [deviceNameHint, setDeviceNameHint] = useState('');
  const [expiresInMinutes, setExpiresInMinutes] = useState(15);
  const [creatingCode, setCreatingCode] = useState(false);
  const [issuedCode, setIssuedCode] = useState<AgentEnrollmentCodeCreateResponse | null>(null);

  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const loadDevices = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const data = await listAgentDevices(signal);
      setDevices(data);
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        return;
      }
      const message =
        err instanceof ApiError ? err.message : 'Unable to load enrolled diagnostic agents.';
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDevices(controller.signal);
    return () => controller.abort();
  }, [loadDevices]);

  const handleGenerateCode = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setCreatingCode(true);
    setError(null);
    try {
      const response = await createAgentEnrollmentCode({
        device_name_hint: deviceNameHint.trim() || null,
        expires_in_minutes: expiresInMinutes,
      });
      setIssuedCode(response);
      setDeviceNameHint('');
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to generate agent enrollment code.',
      );
    } finally {
      setCreatingCode(false);
    }
  };

  const handleConfirmRevoke = async (deviceId: string) => {
    setRevokingId(deviceId);
    setError(null);
    try {
      await revokeAgentDevice(deviceId);
      setConfirmRevokeId(null);
      await loadDevices();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to revoke diagnostic agent.');
    } finally {
      setRevokingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
            <Cpu className="h-6 w-6 text-slate-700 dark:text-slate-300" />
            Diagnostic Agents
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Manage enrolled local diagnostic agents, generate one-time pairing codes, and revoke
            device credentials immediately.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadDevices()}
          className="inline-flex items-center gap-2 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
          <KeyRound className="h-4 w-4 text-slate-700 dark:text-slate-300" />
          Generate One-Time Enrollment Code
        </h2>
        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
          Codes are single-use, short-lived, and never stored in browser storage.
        </p>

        <form onSubmit={handleGenerateCode} className="mt-4 flex flex-wrap items-end gap-4">
          <div className="min-w-[220px] flex-1">
            <label
              htmlFor="device-name-hint"
              className="block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Device Name Hint (optional)
            </label>
            <input
              id="device-name-hint"
              type="text"
              value={deviceNameHint}
              onChange={(e) => setDeviceNameHint(e.target.value)}
              maxLength={120}
              placeholder="e.g. PSE-WIN11-01"
              className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-slate-500 focus:outline-none"
            />
          </div>

          <div className="w-40">
            <label
              htmlFor="expires-in-minutes"
              className="block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Expires (minutes)
            </label>
            <input
              id="expires-in-minutes"
              type="number"
              min={5}
              max={60}
              value={expiresInMinutes}
              onChange={(e) => setExpiresInMinutes(Number(e.target.value))}
              className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-slate-100 focus:border-slate-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={creatingCode}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {creatingCode ? 'Generating...' : 'Generate Enrollment Code'}
          </button>
        </form>

        {issuedCode && (
          <div
            data-testid="issued-enrollment-code"
            className="mt-4 rounded-md border border-amber-300 bg-amber-50 p-4 dark:border-amber-900/60 dark:bg-amber-950/30"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-900 dark:text-amber-200">
                One-Time Enrollment Code (displayed once)
              </p>
              <button
                type="button"
                onClick={() => setIssuedCode(null)}
                className="text-xs font-medium text-amber-900 underline hover:text-amber-700 dark:text-amber-200 dark:hover:text-amber-100"
              >
                Dismiss
              </button>
            </div>
            <p className="mt-2 select-all rounded bg-white dark:bg-slate-900 px-3 py-2 font-mono text-sm font-semibold text-slate-900 dark:text-slate-100 ring-1 ring-amber-200 dark:ring-amber-800/60">
              {issuedCode.enrollment_code}
            </p>
            <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
              Expires at: {formatTimestamp(issuedCode.expires_at)}. Run{' '}
              <code className="rounded bg-amber-100 px-1 py-0.5 font-mono dark:bg-amber-900/60 dark:text-amber-100">
                nexttrace-agent enroll --api-url &lt;API_URL&gt; --code {issuedCode.enrollment_code}
              </code>{' '}
              on your workstation.
            </p>
          </div>
        )}
      </section>

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm">
        <div className="border-b border-slate-200 dark:border-slate-800 px-5 py-4">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Enrolled Devices</h2>
        </div>

        {loading ? (
          <div className="p-6 text-sm text-slate-500 dark:text-slate-400">Loading diagnostic agent devices...</div>
        ) : devices.length === 0 ? (
          <div className="p-6 text-sm text-slate-500 dark:text-slate-400">
            No diagnostic agent devices have been enrolled yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800 text-left text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-xs font-semibold uppercase text-slate-600 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Device</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Platform</th>
                  <th className="px-4 py-3">Capabilities</th>
                  <th className="px-4 py-3">Last Seen</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800 bg-white dark:bg-slate-900">
                {devices.map((device) => (
                  <tr key={device.id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900 dark:text-slate-100">{device.device_name}</div>
                      <div className="font-mono text-xs text-slate-500 dark:text-slate-400">{device.id}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{device.owner_display_name}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          device.status === 'active'
                            ? device.is_stale
                              ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                              : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                            : 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300'
                        }`}
                      >
                        {device.status === 'active'
                          ? device.is_stale
                            ? 'active (stale)'
                            : 'active'
                          : 'revoked'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      <div>
                        {device.os_family} {device.os_version}
                      </div>
                      <div className="text-xs text-slate-500 dark:text-slate-400">v{device.agent_version}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {device.capabilities.map((cap) => (
                          <span
                            key={cap}
                            className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 font-mono text-xs text-slate-700 dark:text-slate-300"
                          >
                            {cap}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-400">
                      {formatTimestamp(device.last_seen_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {device.status === 'active' ? (
                        confirmRevokeId === device.id ? (
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              disabled={revokingId === device.id}
                              onClick={() => void handleConfirmRevoke(device.id)}
                              className="inline-flex items-center gap-1 rounded bg-rose-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                            >
                              <ShieldAlert className="h-3.5 w-3.5" />
                              {revokingId === device.id ? 'Revoking...' : 'Confirm Revoke'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmRevokeId(null)}
                              className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmRevokeId(device.id)}
                            className="rounded border border-rose-300 dark:border-rose-800/70 px-2.5 py-1 text-xs font-medium text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                          >
                            Revoke
                          </button>
                        )
                      ) : (
                        <span className="text-xs text-slate-400">
                          Revoked {formatTimestamp(device.revoked_at)}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
