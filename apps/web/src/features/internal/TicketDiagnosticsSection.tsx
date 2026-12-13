import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, Cpu, Play, RefreshCw, Shield, XCircle } from 'lucide-react';

import {
  type AgentDeviceRead,
  ApiError,
  cancelDiagnosticJob,
  createTicketDiagnosticJob,
  type DiagnosticCapabilityRead,
  type DiagnosticJobRead,
  listAgentDevices,
  listDiagnosticCapabilities,
  listTicketDiagnosticJobs,
} from '@/lib/apiClient';

interface TicketDiagnosticsSectionProps {
  ticketId: string;
  onDiagnosticUpdated: () => void;
}

const STATUS_BADGE: Record<string, string> = {
  queued: 'bg-zinc-100 text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200',
  claimed: 'bg-zinc-200 text-zinc-900 dark:bg-zinc-700 dark:text-zinc-100',
  validating: 'bg-zinc-200 text-zinc-900 dark:bg-zinc-700 dark:text-zinc-100',
  running: 'bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-300',
  succeeded: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  failed: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  timed_out: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  rejected: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  sandbox_unavailable: 'bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-300',
  cancelled: 'bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-400',
};

export function TicketDiagnosticsSection({
  ticketId,
  onDiagnosticUpdated,
}: TicketDiagnosticsSectionProps) {
  const [capabilities, setCapabilities] = useState<DiagnosticCapabilityRead[]>([]);
  const [devices, setDevices] = useState<AgentDeviceRead[]>([]);
  const [jobs, setJobs] = useState<DiagnosticJobRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedCapId, setSelectedCapId] = useState<string>('diagnostic.http_health_check');
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');

  // Structured parameters per capability
  const [httpUrl, setHttpUrl] = useState('');
  const [httpMethod, setHttpMethod] = useState<'HEAD' | 'GET'>('HEAD');
  const [hostname, setHostname] = useState('');
  const [tlsPort, setTlsPort] = useState<443 | 8443>(443);
  const [logExcerpt, setLogExcerpt] = useState('');
  const [ruleSet, setRuleSet] = useState<'all' | 'http_errors' | 'tls_handshake' | 'auth_failures'>(
    'all',
  );

  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const activeDevices = useMemo(
    () => devices.filter((d) => d.status === 'active'),
    [devices],
  );

  const selectedCapability = useMemo(
    () => capabilities.find((c) => c.capability_id === selectedCapId) ?? capabilities[0] ?? null,
    [capabilities, selectedCapId],
  );

  const selectedDevice = useMemo(
    () => activeDevices.find((d) => d.id === selectedDeviceId) ?? null,
    [activeDevices, selectedDeviceId],
  );

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const [capsData, devicesData, jobsData] = await Promise.all([
          listDiagnosticCapabilities(signal),
          listAgentDevices(signal),
          listTicketDiagnosticJobs(ticketId, signal),
        ]);
        setCapabilities(capsData);
        setDevices(devicesData);
        setJobs(jobsData);
        const firstCap = capsData[0];
        if (firstCap) {
          setSelectedCapId((prev) =>
            capsData.some((c) => c.capability_id === prev) ? prev : firstCap.capability_id,
          );
        }
        const firstActive = devicesData.find((d) => d.status === 'active');
        if (firstActive) {
          setSelectedDeviceId((prev) => prev || firstActive.id);
        }
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          return;
        }
        setError(
          err instanceof ApiError ? err.message : 'Unable to load diagnostic tools or jobs.',
        );
      } finally {
        setLoading(false);
      }
    },
    [ticketId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadAll(controller.signal);
    return () => controller.abort();
  }, [loadAll]);

  const buildParameters = (): Record<string, unknown> => {
    if (selectedCapId === 'diagnostic.http_health_check') {
      return { url: httpUrl.trim(), method: httpMethod };
    }
    if (selectedCapId === 'diagnostic.dns_lookup') {
      return { hostname: hostname.trim(), record_types: ['A', 'AAAA'] };
    }
    if (selectedCapId === 'diagnostic.tls_certificate_inspect') {
      return { hostname: hostname.trim(), port: tlsPort };
    }
    return { log_excerpt: logExcerpt, rule_set: ruleSet };
  };

  const targetSummary = useMemo(() => {
    if (selectedCapId === 'diagnostic.http_health_check') {
      return `${httpMethod} ${httpUrl.trim() || '(no URL)'}`;
    }
    if (selectedCapId === 'diagnostic.dns_lookup') {
      return `DNS A/AAAA for ${hostname.trim() || '(no hostname)'}`;
    }
    if (selectedCapId === 'diagnostic.tls_certificate_inspect') {
      return `TLS ${hostname.trim() || '(no hostname)'}:${tlsPort}`;
    }
    return `Offline log analysis (${ruleSet}, ${logExcerpt.length} chars)`;
  }, [selectedCapId, httpMethod, httpUrl, hostname, tlsPort, ruleSet, logExcerpt]);

  const handleLaunch = async () => {
    if (!selectedDeviceId || submitting) {
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await createTicketDiagnosticJob(ticketId, {
        device_id: selectedDeviceId,
        capability_id: selectedCapId,
        parameters: buildParameters(),
      });
      setConfirming(false);
      await loadAll();
      onDiagnosticUpdated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to queue diagnostic job.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    setError(null);
    try {
      await cancelDiagnosticJob(jobId);
      await loadAll();
      onDiagnosticUpdated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to cancel diagnostic job.');
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Cpu className="h-4 w-4 text-slate-700" />
            Sandboxed Diagnostics
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Run predefined, read-only diagnostics inside an isolated container on your enrolled
            agent device. Results are stored as internal-only evidence.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <p className="mt-4 text-xs text-slate-500">Loading diagnostic capabilities...</p>
      ) : (
        <div className="mt-4 space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="diag-capability"
                className="block text-xs font-medium text-slate-700"
              >
                Diagnostic Tool
              </label>
              <select
                id="diag-capability"
                value={selectedCapId}
                onChange={(e) => {
                  setSelectedCapId(e.target.value);
                  setConfirming(false);
                }}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                {capabilities.map((cap) => (
                  <option key={cap.capability_id} value={cap.capability_id}>
                    {cap.name} ({cap.capability_id})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="diag-device" className="block text-xs font-medium text-slate-700">
                Enrolled Engineer Agent
              </label>
              <select
                id="diag-device"
                value={selectedDeviceId}
                onChange={(e) => {
                  setSelectedDeviceId(e.target.value);
                  setConfirming(false);
                }}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                {activeDevices.length === 0 ? (
                  <option value="">No active enrolled agents available</option>
                ) : (
                  activeDevices.map((dev) => (
                    <option key={dev.id} value={dev.id}>
                      {dev.device_name} ({dev.os_family})
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          {selectedCapability && (
            <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs text-slate-700 dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-900 dark:text-slate-100">
                  {selectedCapability.name}
                </span>
                <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-medium text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                  Risk: {selectedCapability.risk_classification}
                </span>
                <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                  Timeout: {selectedCapability.timeout_seconds}s
                </span>
              </div>
              <p className="mt-1">{selectedCapability.description}</p>
            </div>
          )}

          {selectedCapId === 'diagnostic.http_health_check' && (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label htmlFor="diag-http-url" className="block text-xs font-medium text-slate-700">
                  HTTPS Target URL
                </label>
                <input
                  id="diag-http-url"
                  type="url"
                  value={httpUrl}
                  onChange={(e) => setHttpUrl(e.target.value)}
                  placeholder="https://status.example.com/health"
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label
                  htmlFor="diag-http-method"
                  className="block text-xs font-medium text-slate-700"
                >
                  Method
                </label>
                <select
                  id="diag-http-method"
                  value={httpMethod}
                  onChange={(e) => setHttpMethod(e.target.value as 'HEAD' | 'GET')}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  <option value="HEAD">HEAD</option>
                  <option value="GET">GET</option>
                </select>
              </div>
            </div>
          )}

          {(selectedCapId === 'diagnostic.dns_lookup' ||
            selectedCapId === 'diagnostic.tls_certificate_inspect') && (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="diag-hostname"
                  className="block text-xs font-medium text-slate-700"
                >
                  Target Hostname
                </label>
                <input
                  id="diag-hostname"
                  type="text"
                  value={hostname}
                  onChange={(e) => setHostname(e.target.value)}
                  placeholder="api.example.com"
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              {selectedCapId === 'diagnostic.tls_certificate_inspect' && (
                <div>
                  <label htmlFor="diag-port" className="block text-xs font-medium text-slate-700">
                    TLS Port
                  </label>
                  <select
                    id="diag-port"
                    value={tlsPort}
                    onChange={(e) => setTlsPort(Number(e.target.value) as 443 | 8443)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                  >
                    <option value={443}>443</option>
                    <option value={8443}>8443</option>
                  </select>
                </div>
              )}
            </div>
          )}

          {selectedCapId === 'diagnostic.log_pattern_analysis' && (
            <div className="space-y-3">
              <div>
                <label htmlFor="diag-ruleset" className="block text-xs font-medium text-slate-700">
                  Predefined Rule Set
                </label>
                <select
                  id="diag-ruleset"
                  value={ruleSet}
                  onChange={(e) =>
                    setRuleSet(
                      e.target.value as 'all' | 'http_errors' | 'tls_handshake' | 'auth_failures',
                    )
                  }
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  <option value="all">All Predefined Rules</option>
                  <option value="http_errors">HTTP Errors (5xx / 429 / Timeout)</option>
                  <option value="tls_handshake">TLS Handshake & Certificate Errors</option>
                  <option value="auth_failures">Auth Failures (401 / 403 / Token)</option>
                </select>
              </div>
              <div>
                <label
                  htmlFor="diag-log-excerpt"
                  className="block text-xs font-medium text-slate-700"
                >
                  Supplied Log Excerpt (secrets redacted before storage)
                </label>
                <textarea
                  id="diag-log-excerpt"
                  rows={3}
                  value={logExcerpt}
                  onChange={(e) => setLogExcerpt(e.target.value)}
                  placeholder="Paste bounded log excerpt for offline container analysis..."
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs text-slate-900"
                />
              </div>
            </div>
          )}

          {!confirming ? (
            <div className="flex justify-end">
              <button
                type="button"
                disabled={!selectedDeviceId || submitting}
                onClick={() => setConfirming(true)}
                className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <Shield className="h-3.5 w-3.5" />
                Review &amp; Launch Diagnostic
              </button>
            </div>
          ) : (
            <div
              data-testid="diagnostic-confirmation-box"
              className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950"
            >
              <p className="font-semibold">Confirm Sandboxed Diagnostic Execution</p>
              <p className="mt-1">
                Target: <span className="font-mono font-medium">{targetSummary}</span>
              </p>
              <p className="mt-0.5">
                Execution Device:{' '}
                <span className="font-medium">
                  {selectedDevice ? selectedDevice.device_name : selectedDeviceId}
                </span>{' '}
                (isolated container)
              </p>
              <div className="mt-3 flex items-center gap-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => void handleLaunch()}
                  className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {submitting ? 'Queueing...' : 'Confirm & Run Diagnostic'}
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setConfirming(false)}
                  className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          <div className="border-t border-slate-200 pt-4">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Recent Diagnostic Jobs
            </h3>
            {jobs.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">No diagnostic jobs queued for this ticket.</p>
            ) : (
              <ul className="mt-2 space-y-2">
                {jobs.map((job) => (
                  <li
                    key={job.id}
                    className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-slate-900">
                          {job.capability_id}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            STATUS_BADGE[job.status] ?? 'bg-slate-100 text-slate-800'
                          }`}
                        >
                          {job.status}
                        </span>
                        {job.duration_ms !== null && (
                          <span className="text-slate-500">{job.duration_ms} ms</span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-slate-500">Agent: {job.device_name}</span>
                        {(job.status === 'queued' ||
                          job.status === 'claimed' ||
                          job.status === 'validating' ||
                          job.status === 'running') && (
                          <button
                            type="button"
                            onClick={() => void handleCancel(job.id)}
                            className="inline-flex items-center gap-1 rounded border border-rose-300 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-50"
                          >
                            <XCircle className="h-3 w-3" />
                            Cancel
                          </button>
                        )}
                      </div>
                    </div>

                    {job.error_message && (
                      <p className="mt-1.5 text-rose-700">
                        {job.error_code ? `[${job.error_code}] ` : ''}
                        {job.error_message}
                      </p>
                    )}

                    {job.result && (
                      <pre className="mt-2 max-h-40 overflow-auto rounded bg-white p-2 font-mono text-[11px] text-slate-800 ring-1 ring-slate-200">
                        {JSON.stringify(job.result, null, 2)}
                      </pre>
                    )}

                    {job.evidence_id && (
                      <p className="mt-1.5 flex items-center gap-1 text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Stored as internal evidence ({job.evidence_id})
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
