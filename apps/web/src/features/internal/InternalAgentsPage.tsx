import { type FormEvent, useCallback, useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Cpu,
  Download,
  Info,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  Terminal,
  X,
} from 'lucide-react';

import { Badge } from '@/components/Badge';
import { Panel } from '@/components/Panel';
import { Button } from '@/components/ui/Button';
import {
  FormField,
  inputClassName,
  selectClassName,
} from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  TableContainer,
  tableBodyClassName,
  tableHeadClassName,
  tableHeaderCellClassName,
  tableRowClassName,
} from '@/components/ui/Table';
import {
  type AgentDeviceRead,
  type AgentEnrollmentCodeCreateResponse,
  type AgentEnrollmentCodeRead,
  type AgentEnrollmentCodeStatus,
  type AgentInstallerMetadataRead,
  ApiError,
  createAgentEnrollmentCode,
  getAgentInstallerDownloadUrl,
  getAgentInstallerMetadata,
  listAgentDevices,
  listAgentEnrollmentCodes,
  revokeAgentDevice,
  revokeAgentEnrollmentCode,
} from '@/lib/apiClient';

function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return 'Never';
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function formatFileSize(sizeBytes: number | null): string {
  if (!sizeBytes || sizeBytes <= 0) {
    return 'Unknown size';
  }
  if (sizeBytes >= 1024 * 1024) {
    return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.round(sizeBytes / 1024)} KB`;
}

function resolveDeviceDisplayStatus(device: AgentDeviceRead): {
  label: string;
  tone: 'neutral' | 'success' | 'warning' | 'danger';
  summary: string;
} {
  if (device.status === 'revoked') {
    return {
      label: 'Revoked',
      tone: 'danger',
      summary: 'Device token revoked. Local agent stops with exit code 2.',
    };
  }
  if (device.health_status === 'error') {
    return {
      label: 'Error',
      tone: 'danger',
      summary: 'Agent reported an operational error state.',
    };
  }
  if (!device.last_seen_at) {
    return {
      label: 'Enrolled',
      tone: 'neutral',
      summary: 'Credentials provisioned locally; awaiting initial heartbeat.',
    };
  }
  if (device.is_stale) {
    return {
      label: 'Offline',
      tone: 'warning',
      summary: 'No heartbeat received within the active freshness window (3 min).',
    };
  }
  if (device.health_status === 'degraded') {
    return {
      label: 'Online (Degraded)',
      tone: 'warning',
      summary: 'Connected, reporting degraded workstation health.',
    };
  }
  return {
    label: 'Online',
    tone: 'success',
    summary: 'Connected and sending scheduled heartbeats.',
  };
}

function resolveCodeBadge(status: AgentEnrollmentCodeStatus): {
  label: string;
  tone: 'neutral' | 'success' | 'warning' | 'danger';
} {
  switch (status) {
    case 'pending':
      return { label: 'Pending enrollment', tone: 'warning' };
    case 'used':
      return { label: 'Used', tone: 'success' };
    case 'expired':
      return { label: 'Expired', tone: 'neutral' };
    case 'revoked':
      return { label: 'Revoked', tone: 'danger' };
  }
}

function buildEnrollCommand(code: AgentEnrollmentCodeCreateResponse): string {
  const origin =
    typeof window !== 'undefined' && window.location?.origin
      ? window.location.origin
      : 'https://<nexttrace-host>';
  const isLocalHttp =
    origin.startsWith('http://localhost') || origin.startsWith('http://127.0.0.1');
  const hint = code.device_name_hint
    ? ` --device-name "${code.device_name_hint.replaceAll('"', '')}"`
    : '';
  const httpFlag = isLocalHttp ? ' --allow-insecure-localhost-http' : '';
  return `nexttrace-agent.exe enroll --api-url ${origin} --code ${code.enrollment_code}${hint}${httpFlag}`;
}

export function InternalAgentsPage() {
  const [devices, setDevices] = useState<AgentDeviceRead[]>([]);
  const [codes, setCodes] = useState<AgentEnrollmentCodeRead[]>([]);
  const [installer, setInstaller] = useState<AgentInstallerMetadataRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [deviceNameHint, setDeviceNameHint] = useState('');
  const [expiresInMinutes, setExpiresInMinutes] = useState(15);
  const [creatingCode, setCreatingCode] = useState(false);
  const [issuedCode, setIssuedCode] = useState<AgentEnrollmentCodeCreateResponse | null>(null);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const [confirmRevokeDeviceId, setConfirmRevokeDeviceId] = useState<string | null>(null);
  const [revokingDeviceId, setRevokingDeviceId] = useState<string | null>(null);
  const [confirmRevokeCodeId, setConfirmRevokeCodeId] = useState<string | null>(null);
  const [revokingCodeId, setRevokingCodeId] = useState<string | null>(null);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);

  const selectedDevice = devices.find((d) => d.id === selectedDeviceId) ?? null;

  const loadAll = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [deviceList, codeList, installerMeta] = await Promise.all([
        listAgentDevices(signal),
        listAgentEnrollmentCodes(signal),
        getAgentInstallerMetadata(signal),
      ]);
      setDevices(deviceList);
      setCodes(codeList);
      setInstaller(installerMeta);
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        return;
      }
      const message =
        err instanceof ApiError ? err.message : 'Unable to load diagnostic agent workspace data.';
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadAll(controller.signal);
    return () => controller.abort();
  }, [loadAll]);

  const handleCopy = async (key: string, value: string) => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      }
      setCopiedField(key);
      window.setTimeout(() => {
        setCopiedField((prev) => (prev === key ? null : prev));
      }, 2000);
    } catch {
      setError('Clipboard write failed. Copy the displayed text manually.');
    }
  };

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
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to generate agent enrollment code.',
      );
    } finally {
      setCreatingCode(false);
    }
  };

  const handleConfirmRevokeDevice = async (deviceId: string) => {
    setRevokingDeviceId(deviceId);
    setError(null);
    try {
      await revokeAgentDevice(deviceId);
      setConfirmRevokeDeviceId(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to revoke diagnostic agent.');
    } finally {
      setRevokingDeviceId(null);
    }
  };

  const handleConfirmRevokeCode = async (codeId: string) => {
    setRevokingCodeId(codeId);
    setError(null);
    try {
      await revokeAgentEnrollmentCode(codeId);
      setConfirmRevokeCodeId(null);
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to revoke pending enrollment code.',
      );
    } finally {
      setRevokingCodeId(null);
    }
  };

  const issuedCommand = issuedCode ? buildEnrollCommand(issuedCode) : '';
  const pendingCount = codes.filter((c) => c.status === 'pending').length;
  const onlineCount = devices.filter(
    (d) => d.status === 'active' && d.last_seen_at !== null && !d.is_stale && d.health_status !== 'error',
  ).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Diagnostic Agents"
        description="Install the local Windows agent, issue single-use pairing codes, monitor live connectivity, and revoke device credentials."
        breadcrumbs={[
          { label: 'Internal Workspace', to: '/internal' },
          { label: 'Diagnostic Agents' },
        ]}
        meta={
          <>
            <Badge tone={onlineCount > 0 ? 'success' : 'neutral'}>{onlineCount} Online</Badge>
            <Badge tone="neutral">{devices.length} Enrolled</Badge>
            {pendingCount > 0 ? (
              <Badge tone="warning">{pendingCount} Pending code{pendingCount === 1 ? '' : 's'}</Badge>
            ) : null}
          </>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={() => void loadAll()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {error ? <ErrorAlert message={error} onRetry={() => void loadAll()} /> : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-5">
          <Panel
            title="Windows Installer & Setup"
            description="Per-user Windows 10/11 installer with DPAPI credential storage and zero admin privileges."
            action={
              installer?.available ? (
                <Badge tone={installer.signed ? 'success' : 'warning'}>
                  {installer.signed ? 'Signed' : 'Unsigned build'}
                </Badge>
              ) : (
                <Badge tone="neutral">Self-build / CLI</Badge>
              )
            }
          >
            {installer?.available ? (
              <div className="space-y-4">
                <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950/40">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                      {installer.filename}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400">
                      {installer.version ? `v${installer.version}` : installer.platform} ·{' '}
                      {formatFileSize(installer.size_bytes)}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-600 dark:text-slate-400">{installer.min_os}</p>
                  {installer.sha256 ? (
                    <div className="mt-2.5 flex items-center justify-between gap-2 rounded border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-800 dark:bg-slate-900">
                      <span className="truncate font-mono text-[11px] text-slate-600 dark:text-slate-300">
                        SHA-256: {installer.sha256}
                      </span>
                      <Button
                        variant="ghost"
                        size="xs"
                        onClick={() => void handleCopy('sha256', installer.sha256 ?? '')}
                      >
                        {copiedField === 'sha256' ? (
                          <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                        ) : (
                          <Copy className="h-3 w-3" aria-hidden="true" />
                        )}
                        {copiedField === 'sha256' ? 'Copied' : 'Copy'}
                      </Button>
                    </div>
                  ) : null}
                </div>

                {!installer.signed ? (
                  <p className="text-xs leading-relaxed text-amber-800 dark:text-amber-300">
                    This installer package is unsigned (community/local build). Verify the SHA-256
                    checksum above before running on a support workstation.
                  </p>
                ) : null}

                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={getAgentInstallerDownloadUrl()}
                    download
                    className="inline-flex items-center justify-center gap-2 rounded-md bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-50 transition-colors hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Download Windows Installer
                  </a>
                </div>
              </div>
            ) : (
              <div className="space-y-3 text-xs text-slate-600 dark:text-slate-400">
                <p>
                  {installer?.reason ??
                    'No Windows installer package is hosted by this API instance.'}
                </p>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/40">
                  <p className="font-medium text-slate-800 dark:text-slate-200">
                    Build or install locally
                  </p>
                  <p className="mt-1">
                    Build <code className="font-mono">NextTraceAgent-Setup.exe</code> via{' '}
                    <code className="font-mono">
                      apps\agent\scripts\build_windows_installer.ps1
                    </code>
                    . Installs per-user under{' '}
                    <code className="font-mono">%LOCALAPPDATA%\NextTrace\AgentApp</code>.
                  </p>
                </div>
              </div>
            )}

            <ol className="mt-4 space-y-1.5 border-t border-slate-200 pt-3.5 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
              <li>1. Install per-user with NextTraceAgent-Setup.exe (no UAC prompt required).</li>
              <li>2. Generate a single-use pairing code on the right panel.</li>
              <li>
                3. Run <code className="font-mono">nexttrace-agent.exe enroll</code>, then{' '}
                <code className="font-mono">nexttrace-agent.exe start</code>.
              </li>
            </ol>
          </Panel>
        </div>

        <div className="xl:col-span-7">
          <Panel
            title="Issue One-Time Enrollment Code"
            description="Codes are hashed server-side, expire automatically, and are never persisted in browser storage."
          >
            <form onSubmit={handleGenerateCode} className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
                <div className="sm:col-span-8">
                  <FormField label="Device Name Hint (optional)" htmlFor="device-name-hint">
                    <input
                      id="device-name-hint"
                      type="text"
                      value={deviceNameHint}
                      onChange={(e) => setDeviceNameHint(e.target.value)}
                      maxLength={120}
                      placeholder="e.g. PSE-WIN11-01"
                      className={inputClassName}
                    />
                  </FormField>
                </div>

                <div className="sm:col-span-4">
                  <FormField label="Expires In" htmlFor="expires-in-minutes">
                    <select
                      id="expires-in-minutes"
                      value={expiresInMinutes}
                      onChange={(e) => setExpiresInMinutes(Number(e.target.value))}
                      className={`${selectClassName} w-full py-2`}
                    >
                      <option value={5}>5 minutes</option>
                      <option value={15}>15 minutes</option>
                      <option value={30}>30 minutes</option>
                      <option value={60}>60 minutes</option>
                    </select>
                  </FormField>
                </div>
              </div>

              <div className="flex items-center justify-end">
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={creatingCode}
                  className="whitespace-nowrap"
                >
                  <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                  {creatingCode ? 'Generating...' : 'Generate Enrollment Code'}
                </Button>
              </div>
            </form>

            {issuedCode ? (
              <div
                data-testid="issued-enrollment-code"
                className="mt-4 rounded-md border border-amber-300 bg-amber-50/80 p-4 dark:border-amber-800/70 dark:bg-amber-950/30"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-amber-900 dark:text-amber-200">
                    One-Time Enrollment Code (displayed once)
                  </p>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      size="xs"
                      onClick={() => void handleCopy('code', issuedCode.enrollment_code)}
                    >
                      {copiedField === 'code' ? (
                        <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                      ) : (
                        <Copy className="h-3 w-3" aria-hidden="true" />
                      )}
                      {copiedField === 'code' ? 'Copied Code' : 'Copy Code'}
                    </Button>
                    <Button
                      variant="ghost"
                      size="xs"
                      onClick={() => setIssuedCode(null)}
                    >
                      Dismiss
                    </Button>
                  </div>
                </div>

                <p className="mt-2 select-all rounded border border-amber-200 bg-white px-3 py-2 font-mono text-sm font-semibold text-slate-900 dark:border-amber-800/60 dark:bg-slate-900 dark:text-slate-100">
                  {issuedCode.enrollment_code}
                </p>

                <div className="mt-3 rounded border border-amber-200/80 bg-white/90 p-2.5 dark:border-amber-900/50 dark:bg-slate-900/80">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600 dark:text-slate-400">
                      <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
                      Workstation Enroll Command
                    </span>
                    <Button
                      variant="ghost"
                      size="xs"
                      onClick={() => void handleCopy('command', issuedCommand)}
                    >
                      {copiedField === 'command' ? (
                        <Check className="h-3 w-3 text-emerald-600" aria-hidden="true" />
                      ) : (
                        <Copy className="h-3 w-3" aria-hidden="true" />
                      )}
                      {copiedField === 'command' ? 'Copied Command' : 'Copy Command'}
                    </Button>
                  </div>
                  <code className="mt-1.5 block overflow-x-auto whitespace-nowrap font-mono text-xs text-slate-900 dark:text-slate-100">
                    {issuedCommand}
                  </code>
                </div>

                <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
                  Expires at: {formatTimestamp(issuedCode.expires_at)}. After enrollment, launch
                  with <code className="font-mono">nexttrace-agent.exe start</code>.
                </p>
              </div>
            ) : null}
          </Panel>
        </div>
      </div>

      <Panel
        title="Enrolled Devices"
        description="Workstations bound via DPAPI device credentials and actively monitored via outbound heartbeats."
      >
        {loading ? (
          <LoadingState label="Loading diagnostic agent devices..." />
        ) : devices.length === 0 ? (
          <EmptyState
            icon={Cpu}
            title="No diagnostic agent devices enrolled"
            description="Install the Windows agent on your workstation and redeem a single-use pairing code above to enroll."
          />
        ) : (
          <TableContainer>
            <table className="min-w-full text-left text-sm">
              <thead className={tableHeadClassName}>
                <tr>
                  <th className={tableHeaderCellClassName}>Device</th>
                  <th className={tableHeaderCellClassName}>Owner</th>
                  <th className={tableHeaderCellClassName}>Status</th>
                  <th className={tableHeaderCellClassName}>Platform</th>
                  <th className={tableHeaderCellClassName}>Capabilities</th>
                  <th className={tableHeaderCellClassName}>Last Seen</th>
                  <th className={`${tableHeaderCellClassName} text-right`}>Actions</th>
                </tr>
              </thead>
              <tbody className={tableBodyClassName}>
                {devices.map((device) => {
                  const statusInfo = resolveDeviceDisplayStatus(device);
                  const isSelected = selectedDeviceId === device.id;
                  return (
                    <tr
                      key={device.id}
                      className={`${tableRowClassName} ${
                        isSelected ? 'bg-slate-50 dark:bg-slate-800/60' : ''
                      }`}
                    >
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() =>
                            setSelectedDeviceId((prev) => (prev === device.id ? null : device.id))
                          }
                          className="text-left hover:underline"
                        >
                          <div className="font-medium text-slate-900 dark:text-slate-100">
                            {device.device_name}
                          </div>
                          <div className="font-mono text-xs text-slate-500 dark:text-slate-400">
                            {device.id}
                          </div>
                        </button>
                      </td>
                      <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                        {device.owner_display_name}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={statusInfo.tone}>{statusInfo.label}</Badge>
                      </td>
                      <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                        <div>
                          {device.os_family} {device.os_version}
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400">
                          v{device.agent_version}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {device.capabilities.map((cap) => (
                            <span
                              key={cap}
                              className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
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
                        <div className="inline-flex items-center justify-end gap-2">
                          <Button
                            variant="ghost"
                            size="xs"
                            onClick={() =>
                              setSelectedDeviceId((prev) => (prev === device.id ? null : device.id))
                            }
                          >
                            <Info className="h-3.5 w-3.5" aria-hidden="true" />
                            Details
                          </Button>
                          {device.status === 'active' ? (
                            confirmRevokeDeviceId === device.id ? (
                              <>
                                <Button
                                  variant="destructive"
                                  size="xs"
                                  disabled={revokingDeviceId === device.id}
                                  onClick={() => void handleConfirmRevokeDevice(device.id)}
                                >
                                  <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                                  {revokingDeviceId === device.id
                                    ? 'Revoking...'
                                    : 'Confirm Revoke'}
                                </Button>
                                <Button
                                  variant="secondary"
                                  size="xs"
                                  onClick={() => setConfirmRevokeDeviceId(null)}
                                >
                                  Cancel
                                </Button>
                              </>
                            ) : (
                              <Button
                                variant="destructive-outline"
                                size="xs"
                                onClick={() => setConfirmRevokeDeviceId(device.id)}
                              >
                                Revoke
                              </Button>
                            )
                          ) : (
                            <span className="text-xs text-slate-400">
                              Revoked {formatTimestamp(device.revoked_at)}
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableContainer>
        )}
      </Panel>

      {selectedDevice ? (
        <Panel
          title={`Device Details: ${selectedDevice.device_name}`}
          description={resolveDeviceDisplayStatus(selectedDevice).summary}
          action={
            <Button
              variant="ghost"
              size="xs"
              onClick={() => setSelectedDeviceId(null)}
              aria-label="Close device details"
            >
              <X className="h-4 w-4" aria-hidden="true" />
              Close
            </Button>
          }
        >
          <div className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="font-medium text-slate-500 dark:text-slate-400">Device ID</p>
              <p className="mt-1 font-mono text-slate-900 dark:text-slate-100">
                {selectedDevice.id}
              </p>
            </div>
            <div>
              <p className="font-medium text-slate-500 dark:text-slate-400">Owner</p>
              <p className="mt-1 text-slate-900 dark:text-slate-100">
                {selectedDevice.owner_display_name}
              </p>
            </div>
            <div>
              <p className="font-medium text-slate-500 dark:text-slate-400">Enrolled At</p>
              <p className="mt-1 text-slate-900 dark:text-slate-100">
                {formatTimestamp(selectedDevice.created_at)}
              </p>
            </div>
            <div>
              <p className="font-medium text-slate-500 dark:text-slate-400">
                Credential Rotated
              </p>
              <p className="mt-1 text-slate-900 dark:text-slate-100">
                {selectedDevice.credential_rotated_at
                  ? formatTimestamp(selectedDevice.credential_rotated_at)
                  : 'Initial credential'}
              </p>
            </div>
          </div>

          <div className="mt-4 rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950/40 dark:text-slate-400">
            <p className="font-medium text-slate-800 dark:text-slate-200">
              Workstation diagnostics &amp; credential commands
            </p>
            <div className="mt-1.5 flex flex-wrap gap-3 font-mono text-[11px]">
              <span>nexttrace-agent.exe status --check-connectivity</span>
              <span>nexttrace-agent.exe rotate-token</span>
              <span>Logs: %LOCALAPPDATA%\NextTrace\Agent\logs\nexttrace-agent.log</span>
            </div>
          </div>
        </Panel>
      ) : null}

      <Panel
        title="Recent Pairing Codes"
        description="Non-secret lifecycle audit of issued single-use pairing codes. Raw codes cannot be retrieved after creation."
      >
        {loading ? (
          <LoadingState label="Loading pairing code history..." />
        ) : codes.length === 0 ? (
          <EmptyState
            icon={KeyRound}
            title="No pairing codes generated"
            description="Generate an enrollment code above when provisioning a new workstation."
          />
        ) : (
          <TableContainer>
            <table className="min-w-full text-left text-sm">
              <thead className={tableHeadClassName}>
                <tr>
                  <th className={tableHeaderCellClassName}>Hint</th>
                  <th className={tableHeaderCellClassName}>Issued By</th>
                  <th className={tableHeaderCellClassName}>Status</th>
                  <th className={tableHeaderCellClassName}>Expires</th>
                  <th className={tableHeaderCellClassName}>Linked Device</th>
                  <th className={`${tableHeaderCellClassName} text-right`}>Action</th>
                </tr>
              </thead>
              <tbody className={tableBodyClassName}>
                {codes.map((item) => {
                  const badge = resolveCodeBadge(item.status);
                  return (
                    <tr key={item.id} className={tableRowClassName}>
                      <td className="px-4 py-2.5 text-slate-900 dark:text-slate-100">
                        {item.device_name_hint ?? 'Any workstation'}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">
                        {item.created_by_display_name}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge tone={badge.tone}>{badge.label}</Badge>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-600 dark:text-slate-400">
                        {formatTimestamp(item.expires_at)}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-xs text-slate-600 dark:text-slate-400">
                        {item.used_by_device_id ? item.used_by_device_id : '—'}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {item.status === 'pending' ? (
                          confirmRevokeCodeId === item.id ? (
                            <div className="inline-flex items-center gap-2">
                              <Button
                                variant="destructive"
                                size="xs"
                                disabled={revokingCodeId === item.id}
                                onClick={() => void handleConfirmRevokeCode(item.id)}
                              >
                                {revokingCodeId === item.id ? 'Revoking...' : 'Confirm Code Revoke'}
                              </Button>
                              <Button
                                variant="secondary"
                                size="xs"
                                onClick={() => setConfirmRevokeCodeId(null)}
                              >
                                Cancel
                              </Button>
                            </div>
                          ) : (
                            <Button
                              variant="destructive-outline"
                              size="xs"
                              onClick={() => setConfirmRevokeCodeId(item.id)}
                            >
                              Revoke Code
                            </Button>
                          )
                        ) : (
                          <span className="text-xs text-slate-400">
                            {item.used_at
                              ? `Used ${formatTimestamp(item.used_at)}`
                              : item.revoked_at
                                ? `Revoked ${formatTimestamp(item.revoked_at)}`
                                : 'Closed'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableContainer>
        )}
      </Panel>
    </div>
  );
}
