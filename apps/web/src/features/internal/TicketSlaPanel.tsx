import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, PauseCircle, ShieldAlert } from 'lucide-react';

import {
  acknowledgeEscalation,
  ApiError,
  getTicketSla,
  listEscalations,
  listTicketSlaEvents,
  resolveEscalation,
  type SlaClockStatus,
  type TicketEscalationRead,
  type TicketSlaEventRead,
  type TicketSlaRead,
} from '@/lib/apiClient';
import { formatDurationSeconds } from './slaDisplay';

interface TicketSlaPanelProps {
  ticketId: string;
  canManageSla: boolean;
  reloadNonce: number;
}

const CLOCK_BADGE: Record<SlaClockStatus, string> = {
  active: 'bg-zinc-100 text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200',
  paused: 'bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-300',
  met: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  breached: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
};

export function TicketSlaPanel({ ticketId, canManageSla, reloadNonce }: TicketSlaPanelProps) {
  const [sla, setSla] = useState<TicketSlaRead | null>(null);
  const [events, setEvents] = useState<TicketSlaEventRead[]>([]);
  const [escalations, setEscalations] = useState<TicketEscalationRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [notConfigured, setNotConfigured] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mutatingId, setMutatingId] = useState<string | null>(null);

  const loadSla = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setNotConfigured(false);
      try {
        const slaData = await getTicketSla(ticketId, signal);
        setSla(slaData);
        const [evData, escData] = await Promise.all([
          listTicketSlaEvents(ticketId, signal),
          listEscalations({ ticketId }, signal),
        ]);
        setEvents(evData);
        setEscalations(escData);
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          return;
        }
        if (err instanceof ApiError && err.status === 404) {
          setNotConfigured(true);
          setSla(null);
        } else {
          setError(err instanceof ApiError ? err.message : 'Unable to load SLA status.');
        }
      } finally {
        setLoading(false);
      }
    },
    [ticketId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadSla(controller.signal);
    return () => controller.abort();
  }, [loadSla, reloadNonce]);

  const handleAcknowledge = async (escId: string) => {
    setMutatingId(escId);
    setError(null);
    try {
      await acknowledgeEscalation(escId);
      await loadSla();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to acknowledge escalation.');
    } finally {
      setMutatingId(null);
    }
  };

  const handleResolve = async (escId: string) => {
    setMutatingId(escId);
    setError(null);
    try {
      await resolveEscalation(escId);
      await loadSla();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to resolve escalation.');
    } finally {
      setMutatingId(null);
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
        <Clock className="h-4 w-4" aria-hidden="true" />
        SLA &amp; Escalations
      </h2>

      {error && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">Loading SLA targets...</p>
      ) : notConfigured || !sla ? (
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
          No active SLA policy matched this ticket at creation.
        </p>
      ) : (
        <div className="mt-3 space-y-4 text-xs">
          <div className="flex items-center justify-between text-slate-600 dark:text-slate-400">
            <span className="font-medium text-slate-900 dark:text-slate-100">
              {sla.policy_name} (v{sla.policy_version})
            </span>
            {sla.is_paused && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-300">
                <PauseCircle className="h-3.5 w-3.5" aria-hidden="true" />
                Paused (waiting on customer)
              </span>
            )}
          </div>

          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700 dark:text-slate-200">First Response</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  CLOCK_BADGE[sla.first_response_status]
                }`}
              >
                {sla.first_response_status}
              </span>
            </div>
            <p className="tabular-nums text-slate-600 dark:text-slate-300">
              {formatDurationSeconds(
                sla.first_response_remaining_seconds,
                sla.first_response_status,
                sla.is_paused,
              )}
            </p>
            <p className="text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
              Deadline:{' '}
              {sla.first_response_deadline_at
                ? new Date(sla.first_response_deadline_at).toLocaleString()
                : 'Not set'}
            </p>
          </div>

          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700 dark:text-slate-200">Resolution</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  CLOCK_BADGE[sla.resolution_status]
                }`}
              >
                {sla.resolution_status}
              </span>
            </div>
            <p className="tabular-nums text-slate-600 dark:text-slate-300">
              {formatDurationSeconds(
                sla.resolution_remaining_seconds,
                sla.resolution_status,
                sla.is_paused,
              )}
            </p>
            <p className="text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
              Deadline:{' '}
              {sla.resolution_deadline_at
                ? new Date(sla.resolution_deadline_at).toLocaleString()
                : 'Not set'}
            </p>
          </div>

          {escalations.length > 0 && (
            <div className="space-y-2">
              <h3 className="flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-200">
                <ShieldAlert className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />
                Escalations
              </h3>
              {escalations.map((esc) => (
                <div
                  key={esc.id}
                  className="rounded-md border border-rose-200 bg-rose-50 p-2.5 text-xs dark:border-rose-900/60 dark:bg-rose-950/30"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-rose-950 dark:text-rose-200">
                      Level {esc.level_order} ({esc.sla_metric})
                    </span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[11px] font-medium text-rose-900 dark:bg-slate-900 dark:text-rose-300">
                      {esc.status}
                    </span>
                  </div>
                  <p className="mt-1 text-rose-900 dark:text-rose-200">
                    Target: {esc.target_display_name ?? esc.target_type}
                  </p>
                  {canManageSla && esc.status !== 'resolved' && (
                    <div className="mt-2 flex items-center gap-2">
                      {esc.status === 'open' && (
                        <button
                          type="button"
                          disabled={mutatingId === esc.id}
                          onClick={() => void handleAcknowledge(esc.id)}
                          className="rounded bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
                        >
                          Acknowledge
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={mutatingId === esc.id}
                        onClick={() => void handleResolve(esc.id)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                      >
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                        Resolve
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {events.length > 0 && (
            <div>
              <h3 className="font-semibold text-slate-700 dark:text-slate-200">SLA History</h3>
              <ul className="mt-1.5 space-y-1.5">
                {events.slice(0, 6).map((ev) => (
                  <li
                    key={ev.id}
                    className="border-l-2 border-slate-200 pl-2 text-[11px] dark:border-slate-700"
                  >
                    <span className="font-medium text-slate-800 dark:text-slate-200">
                      {ev.summary}
                    </span>
                    <span className="block tabular-nums text-slate-400 dark:text-slate-500">
                      {new Date(ev.created_at).toLocaleString()}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
