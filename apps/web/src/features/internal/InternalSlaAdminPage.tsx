import { type FormEvent, useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Calendar, ShieldAlert } from 'lucide-react';

import { EmptyState } from '@/components/EmptyState';
import { ButtonLink } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { selectClassName } from '@/components/ui/FormControls';
import { useAuth } from '@/features/auth/AuthContext';
import { isPlatformAdminUser } from '@/features/auth/routeAccess';
import {
  acknowledgeEscalation,
  ApiError,
  type BusinessCalendarRead,
  createBusinessCalendar,
  createSlaPolicy,
  getOrganizationSlaSummary,
  listBusinessCalendars,
  listEscalationPolicies,
  listEscalations,
  listSlaPolicies,
  type OrganizationSlaSummaryRead,
  resolveEscalation,
  type SlaPolicyRead,
  type TicketEscalationRead,
  updateSlaPolicy,
} from '@/lib/apiClient';

export function InternalSlaAdminPage() {
  const { user } = useAuth();
  const orgs = useMemo(() => user?.support_organizations ?? [], [user?.support_organizations]);
  const canManageSla = (user?.permissions ?? []).includes('support.sla.manage');

  const [selectedOrgId, setSelectedOrgId] = useState<string>(orgs[0]?.id ?? '');
  const [summary, setSummary] = useState<OrganizationSlaSummaryRead | null>(null);
  const [policies, setPolicies] = useState<SlaPolicyRead[]>([]);
  const [calendars, setCalendars] = useState<BusinessCalendarRead[]>([]);
  const [escalations, setEscalations] = useState<TicketEscalationRead[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Calendar form
  const [calName, setCalName] = useState('');
  const [calTz, setCalTz] = useState('UTC');

  // Policy form
  const [policyName, setPolicyName] = useState('');
  const [firstRespMins, setFirstRespMins] = useState(60);
  const [resMins, setResMins] = useState(480);
  const [useBizHours, setUseBizHours] = useState(false);
  const [selectedCalId, setSelectedCalId] = useState('');

  useEffect(() => {
    if (!selectedOrgId && orgs[0]?.id) {
      setSelectedOrgId(orgs[0].id);
    }
  }, [orgs, selectedOrgId]);

  const loadOrgData = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedOrgId) {
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const [sumData, polData, calData, , escData] = await Promise.all([
          getOrganizationSlaSummary(selectedOrgId, signal),
          listSlaPolicies(selectedOrgId, signal),
          listBusinessCalendars(selectedOrgId, signal),
          listEscalationPolicies(selectedOrgId, signal),
          listEscalations({}, signal),
        ]);
        setSummary(sumData);
        setPolicies(polData);
        setCalendars(calData);
        setEscalations(escData.filter((e) => e.organization_id === selectedOrgId));
        if (calData[0] && !selectedCalId) {
          setSelectedCalId(calData[0].id);
        }
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          return;
        }
        setError(err instanceof ApiError ? err.message : 'Unable to load SLA administration data.');
      } finally {
        setLoading(false);
      }
    },
    [selectedOrgId, selectedCalId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadOrgData(controller.signal);
    return () => controller.abort();
  }, [loadOrgData]);

  const handleCreateCalendar = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedOrgId || !canManageSla) return;
    setError(null);
    try {
      await createBusinessCalendar(selectedOrgId, {
        name: calName.trim(),
        timezone: calTz.trim(),
        working_days: [0, 1, 2, 3, 4],
        working_intervals: [{ start: '09:00', end: '17:00' }],
      });
      setCalName('');
      await loadOrgData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create business calendar.');
    }
  };

  const handleCreatePolicy = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedOrgId || !canManageSla) return;
    setError(null);
    try {
      await createSlaPolicy(selectedOrgId, {
        name: policyName.trim(),
        priorities: ['high', 'urgent', 'normal', 'low'],
        first_response_target_minutes: firstRespMins,
        resolution_target_minutes: resMins,
        use_business_hours: useBizHours,
        business_calendar_id: useBizHours ? selectedCalId || null : null,
        pause_on_waiting_on_customer: true,
      });
      setPolicyName('');
      await loadOrgData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create SLA policy.');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="SLA & Escalation Management"
        description="Configure organization-specific SLA targets, business calendars, and manage active escalations."
        actions={
          <select
            aria-label="Organization"
            value={selectedOrgId}
            onChange={(e) => setSelectedOrgId(e.target.value)}
            className={selectClassName}
          >
            {orgs.length === 0 ? (
              <option value="">No authorized support organizations</option>
            ) : (
              orgs.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))
            )}
          </select>
        }
      />

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {orgs.length === 0 ? (
        <EmptyState
          icon={Calendar}
          title="No active organization support grants"
          description="Organization-level SLA policies, business calendars, and escalation queues require an active support grant for a customer organization."
          action={
            isPlatformAdminUser(user) ? (
              <ButtonLink to="/internal/admin/support-grants" variant="secondary" size="sm">
                Manage Support Grants
              </ButtonLink>
            ) : undefined
          }
        />
      ) : (
        <>
          {summary && (
            <div className="grid gap-4 sm:grid-cols-4">
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">Tracked Tickets</div>
                <div className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">
                  {summary.total_tracked}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">Paused</div>
                <div className="mt-1 text-2xl font-semibold text-amber-700 dark:text-amber-400">
                  {summary.paused_count}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">Response Breached</div>
                <div className="mt-1 text-2xl font-semibold text-rose-700 dark:text-rose-400">
                  {summary.response_breached_count}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">Open Escalations</div>
                <div className="mt-1 text-2xl font-semibold text-rose-700 dark:text-rose-400">
                  {summary.open_escalations_count}
                </div>
              </div>
            </div>
          )}

      {loading ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading SLA configuration...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
              <Calendar className="h-4 w-4 text-slate-700 dark:text-slate-300" />
              Business Calendars
            </h2>
            <ul className="mt-3 space-y-2 text-xs">
              {calendars.map((c) => (
                <li key={c.id} className="rounded border border-slate-200 dark:border-slate-800 p-2.5">
                  <div className="font-medium text-slate-900 dark:text-slate-100">{c.name}</div>
                  <div className="text-slate-600 dark:text-slate-400">Timezone: {c.timezone}</div>
                </li>
              ))}
              {calendars.length === 0 && (
                <li className="text-slate-500 dark:text-slate-400">No business calendars configured.</li>
              )}
            </ul>

            {canManageSla && selectedOrgId && (
              <form onSubmit={handleCreateCalendar} className="mt-4 space-y-2 border-t pt-3">
                <input
                  type="text"
                  required
                  value={calName}
                  onChange={(e) => setCalName(e.target.value)}
                  placeholder="Calendar name (e.g. US East Business)"
                  className="w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                />
                <input
                  type="text"
                  required
                  value={calTz}
                  onChange={(e) => setCalTz(e.target.value)}
                  placeholder="IANA Timezone (e.g. America/New_York)"
                  className="w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                />
                <button
                  type="submit"
                  className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  Create Business Calendar
                </button>
              </form>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">SLA Policies</h2>
            <ul className="mt-3 space-y-2 text-xs">
              {policies.map((p) => (
                <li
                  key={p.id}
                  className="flex items-center justify-between rounded border border-slate-200 dark:border-slate-800 p-2.5"
                >
                  <div>
                    <div className="font-medium text-slate-900 dark:text-slate-100">
                      {p.name} (v{p.version})
                    </div>
                    <div className="text-slate-600 dark:text-slate-400">
                      First response: {p.first_response_target_minutes}m · Resolution:{' '}
                      {p.resolution_target_minutes}m
                    </div>
                  </div>
                  {canManageSla && (
                    <button
                      type="button"
                      onClick={() =>
                        void updateSlaPolicy(selectedOrgId, p.id, {
                          is_active: !p.is_active,
                        }).then(() => loadOrgData())
                      }
                      className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1 text-[11px] font-medium text-slate-700 dark:text-slate-300"
                    >
                      {p.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  )}
                </li>
              ))}
              {policies.length === 0 && (
                <li className="text-slate-500 dark:text-slate-400">No SLA policies configured.</li>
              )}
            </ul>

            {canManageSla && selectedOrgId && (
              <form onSubmit={handleCreatePolicy} className="mt-4 space-y-2 border-t pt-3">
                <input
                  type="text"
                  required
                  value={policyName}
                  onChange={(e) => setPolicyName(e.target.value)}
                  placeholder="Policy name (e.g. Enterprise Standard)"
                  className="w-full rounded border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min={1}
                    value={firstRespMins}
                    onChange={(e) => setFirstRespMins(Number(e.target.value))}
                    aria-label="First response target minutes"
                    className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1.5 text-xs"
                  />
                  <input
                    type="number"
                    min={1}
                    value={resMins}
                    onChange={(e) => setResMins(Number(e.target.value))}
                    aria-label="Resolution target minutes"
                    className="rounded border border-slate-300 dark:border-slate-700 px-2 py-1.5 text-xs"
                  />
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={useBizHours}
                    onChange={(e) => setUseBizHours(e.target.checked)}
                  />
                  Use Business Hours Calendar
                </label>
                {useBizHours && (
                  <select
                    value={selectedCalId}
                    onChange={(e) => setSelectedCalId(e.target.value)}
                    className="w-full rounded border border-slate-300 dark:border-slate-700 px-2 py-1.5 text-xs"
                  >
                    {calendars.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  type="submit"
                  className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  Create SLA Policy
                </button>
              </form>
            )}
          </section>
        </div>
      )}

      <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
          <ShieldAlert className="h-4 w-4 text-rose-600" />
          Escalation Queue
        </h2>
        {escalations.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">No escalations for this organization.</p>
        ) : (
          <ul className="mt-3 space-y-2 text-xs">
            {escalations.map((esc) => (
              <li
                key={esc.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 dark:border-slate-800 p-3"
              >
                <div>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    Level {esc.level_order} ({esc.sla_metric})
                  </span>{' '}
                  · <span className="text-slate-600 dark:text-slate-400">Status: {esc.status}</span>
                </div>
                {canManageSla && esc.status !== 'resolved' && (
                  <div className="flex gap-2">
                    {esc.status === 'open' && (
                      <button
                        type="button"
                        onClick={() => void acknowledgeEscalation(esc.id).then(() => loadOrgData())}
                        className="rounded bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white"
                      >
                        Acknowledge
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => void resolveEscalation(esc.id).then(() => loadOrgData())}
                      className="rounded border border-slate-300 dark:border-slate-700 px-2.5 py-1 text-[11px] font-medium text-slate-700 dark:text-slate-300"
                    >
                      Resolve
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
        </>
      )}
    </div>
  );
}
