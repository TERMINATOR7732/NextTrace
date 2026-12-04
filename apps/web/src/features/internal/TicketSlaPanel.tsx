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

interface TicketSlaPanelProps {
  ticketId: string;
  canManageSla: boolean;
  reloadNonce: number;
}

const CLOCK_BADGE: Record<SlaClockStatus, string> = {
  active: 'bg-sky-100 text-sky-800',
  paused: 'bg-amber-100 text-amber-900',
  met: 'bg-emerald-100 text-emerald-800',
  breached: 'bg-rose-100 text-rose-800',
};

function formatDurationSeconds(seconds: number | null): string {
  if (seconds === null) {
    return 'Completed';
  }
  const abs = Math.abs(seconds);
  const hours = Math.floor(abs / 3600);
  const mins = Math.floor((abs % 3600) / 60);
  const formatted = hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  return seconds < 0 ? `Overdue by ${formatted}` : `${formatted} remaining`;
}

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
    <section className="rounded-lg border border-slate-200 bg-white p-5">
      <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500">
        <Clock className="h-4 w-4" />
        SLA &amp; Escalations
      </h2>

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
        <p className="mt-3 text-xs text-slate-500">Loading SLA targets...</p>
      ) : notConfigured || !sla ? (
        <p className="mt-3 text-xs text-slate-500">
          No active SLA policy matched this ticket at creation.
        </p>
      ) : (
        <div className="mt-3 space-y-4 text-xs">
          <div className="flex items-center justify-between text-slate-600">
            <span className="font-medium text-slate-900">
              {sla.policy_name} (v{sla.policy_version})
            </span>
            {sla.is_paused && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-900">
                <PauseCircle className="h-3.5 w-3.5" />
                Paused (waiting on customer)
              </span>
            )}
          </div>

          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700">First Response</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  CLOCK_BADGE[sla.first_response_status]
                }`}
              >
                {sla.first_response_status}
              </span>
            </div>
            <p className="text-slate-600">
              {formatDurationSeconds(sla.first_response_remaining_seconds)}
            </p>
            <p className="text-[11px] text-slate-500">
              Deadline: {new Date(sla.first_response_deadline_at).toLocaleString()}
            </p>
          </div>

          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700">Resolution</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  CLOCK_BADGE[sla.resolution_status]
                }`}
              >
                {sla.resolution_status}
              </span>
            </div>
            <p className="text-slate-600">
              {formatDurationSeconds(sla.resolution_remaining_seconds)}
            </p>
            <p className="text-[11px] text-slate-500">
              Deadline: {new Date(sla.resolution_deadline_at).toLocaleString()}
            </p>
          </div>

          {escalations.length > 0 && (
            <div className="space-y-2">
              <h3 className="flex items-center gap-1.5 font-semibold text-slate-700">
                <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
                Escalations
              </h3>
              {escalations.map((esc) => (
                <div
                  key={esc.id}
                  className="rounded-md border border-rose-200 bg-rose-50 p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-rose-950">
                      Level {esc.level_order} ({esc.sla_metric})
                    </span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[11px] font-medium text-rose-900">
                      {esc.status}
                    </span>
                  </div>
                  <p className="mt-1 text-rose-900">
                    Target: {esc.target_display_name ?? esc.target_type}
                  </p>
                  {canManageSla && esc.status !== 'resolved' && (
                    <div className="mt-2 flex items-center gap-2">
                      {esc.status === 'open' && (
                        <button
                          type="button"
                          disabled={mutatingId === esc.id}
                          onClick={() => void handleAcknowledge(esc.id)}
                          className="rounded bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                        >
                          Acknowledge
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={mutatingId === esc.id}
                        onClick={() => void handleResolve(esc.id)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3 w-3" />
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
              <h3 className="font-semibold text-slate-700">SLA History</h3>
              <ul className="mt-1.5 space-y-1.5">
                {events.slice(0, 6).map((ev) => (
                  <li key={ev.id} className="border-l-2 border-slate-200 pl-2 text-[11px]">
                    <span className="font-medium text-slate-800">{ev.summary}</span>
                    <span className="block text-slate-400">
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
