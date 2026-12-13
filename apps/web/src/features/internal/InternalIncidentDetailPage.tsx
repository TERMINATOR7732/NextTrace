import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  addIncidentNote,
  addPostmortemAction,
  changeInternalIncidentSeverity,
  getInternalIncidentDetail,
  IncidentDetailRead,
  IncidentSeverity,
  IncidentStatus,
  publishIncidentCustomerUpdate,
  publishIncidentPostmortem,
  reviewIncidentPostmortem,
  submitIncidentPostmortem,
  transitionInternalIncident,
  upsertIncidentPostmortem,
} from '@/lib/apiClient';

export function InternalIncidentDetailPage() {
  const { incidentId } = useParams<{ incidentId: string }>();
  const { user } = useAuth();
  const perms = user?.permissions ?? [];
  const canManage = perms.includes('support.incidents.manage');
  const canPublishCust = perms.includes('support.incidents.publish');
  const canReviewPir = perms.includes('support.postmortems.review');
  const canPublishPir = perms.includes('support.postmortems.publish');

  const [incident, setIncident] = useState<IncidentDetailRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [nextStatus, setNextStatus] = useState<IncidentStatus>('investigating');
  const [justification, setJustification] = useState('');
  const [nextSeverity, setNextSeverity] = useState<IncidentSeverity>('sev2');
  const [severityReason, setSeverityReason] = useState('');

  const [noteSummary, setNoteSummary] = useState('');
  const [noteBody, setNoteBody] = useState('');

  const [custTitle, setCustTitle] = useState('');
  const [custBody, setCustBody] = useState('');
  const [selectedOrgs, setSelectedOrgs] = useState<string[]>([]);
  const [confirmCustVisible, setConfirmCustVisible] = useState(false);

  const [pirSummary, setPirSummary] = useState('');
  const [pirImpact, setPirImpact] = useState('');
  const [pirTimeline, setPirTimeline] = useState('');
  const [pirDetection, setPirDetection] = useState('');
  const [pirRootCause, setPirRootCause] = useState('');
  const [actionTitle, setActionTitle] = useState('');

  const refresh = useCallback(async (signal?: AbortSignal) => {
    if (!incidentId) return;
    setLoading(true);
    try {
      const data = await getInternalIncidentDetail(incidentId, signal);
      setIncident(data);
      setNextStatus(data.status);
      setNextSeverity(data.severity);
      setSelectedOrgs(data.organizations.map((o) => o.organization_id));
      if (data.post_incident_review) {
        setPirSummary(data.post_incident_review.summary);
        setPirImpact(data.post_incident_review.customer_service_impact);
        setPirTimeline(data.post_incident_review.timeline_summary);
        setPirDetection(data.post_incident_review.detection_method);
        setPirRootCause(data.post_incident_review.root_cause ?? '');
      }
      setError(null);
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setError(err instanceof Error ? err.message : 'Failed to load incident.');
      }
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  if (loading && !incident) {
    return <div className="p-6 text-sm text-slate-500 dark:text-slate-400">Loading incident details...</div>;
  }

  if (!incident) {
    return (
      <div className="rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200">
        {error ?? 'Incident not found.'}
      </div>
    );
  }

  const handleTransition = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await transitionInternalIncident(incident.id, {
        status: nextStatus,
        ...(justification ? { justification } : {}),
      });
      setIncident(updated);
      setJustification('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Transition failed.');
    }
  };

  const handleSeverityChange = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await changeInternalIncidentSeverity(incident.id, {
        severity: nextSeverity,
        reason: severityReason,
      });
      setIncident(updated);
      setSeverityReason('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Severity update failed.');
    }
  };

  const handleAddNote = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await addIncidentNote(incident.id, { summary: noteSummary, body: noteBody });
      setIncident(updated);
      setNoteSummary('');
      setNoteBody('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to post internal note.');
    }
  };

  const handlePublishCustomerUpdate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await publishIncidentCustomerUpdate(incident.id, {
        organization_ids: selectedOrgs,
        title: custTitle,
        body: custBody,
        confirm_customer_visible: confirmCustVisible,
      });
      setIncident(updated);
      setCustTitle('');
      setCustBody('');
      setConfirmCustVisible(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to publish customer update.');
    }
  };

  const handleSavePir = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await upsertIncidentPostmortem(incident.id, {
        summary: pirSummary,
        customer_service_impact: pirImpact,
        timeline_summary: pirTimeline,
        detection_method: pirDetection,
        ...(pirRootCause ? { root_cause: pirRootCause } : {}),
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save PIR.');
    }
  };

  const handleAddAction = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await addPostmortemAction(incident.id, { title: actionTitle });
      setActionTitle('');
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add action item.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {incident.reference} · {incident.severity.toUpperCase()} · {incident.status}
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">{incident.title}</h1>
          <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">{incident.description}</p>
        </div>
        <Link
          to="/internal/incidents"
          className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60"
        >
          Back to Incidents
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          {error}
        </div>
      )}

      {canManage && (
        <div className="grid gap-4 md:grid-cols-2">
          <form
            onSubmit={handleTransition}
            className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Lifecycle Transition</h2>
            <div className="flex gap-2">
              <select
                aria-label="Target incident status"
                value={nextStatus}
                onChange={(e) => setNextStatus(e.target.value as IncidentStatus)}
                className="flex-1 rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
              >
                <option value="detected">Detected</option>
                <option value="investigating">Investigating</option>
                <option value="identified">Identified</option>
                <option value="mitigating">Mitigating</option>
                <option value="monitoring">Monitoring</option>
                <option value="resolved">Resolved</option>
                <option value="closed">Closed</option>
              </select>
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
              >
                Update Status
              </button>
            </div>
            <input
              value={justification}
              onChange={(e) => setJustification(e.target.value)}
              placeholder="Justification (required if reopening resolved/closed)"
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
          </form>

          <form
            onSubmit={handleSeverityChange}
            className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Severity Classification</h2>
            <div className="flex gap-2">
              <select
                aria-label="Target severity"
                value={nextSeverity}
                onChange={(e) => setNextSeverity(e.target.value as IncidentSeverity)}
                className="flex-1 rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
              >
                <option value="sev1">SEV1</option>
                <option value="sev2">SEV2</option>
                <option value="sev3">SEV3</option>
                <option value="sev4">SEV4</option>
              </select>
              <button
                type="submit"
                className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-200"
              >
                Change Severity
              </button>
            </div>
            <input
              required
              minLength={3}
              value={severityReason}
              onChange={(e) => setSeverityReason(e.target.value)}
              placeholder="Reason for severity change"
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
          </form>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Linked Tickets & SLA Status ({incident.linked_tickets.length})
          </h2>
          {incident.linked_tickets.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No tickets linked yet.</p>
          ) : (
            <ul className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
              {incident.linked_tickets.map((t) => (
                <li key={t.link_id} className="py-2.5">
                  <div className="flex items-center justify-between">
                    <Link
                      to={`/internal/tickets/${t.ticket_id}`}
                      className="font-medium text-slate-900 dark:text-slate-100 hover:underline"
                    >
                      {t.reference} — {t.title}
                    </Link>
                    <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs uppercase text-slate-700 dark:text-slate-300">
                      SLA: {t.sla_status ?? 'none'}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {t.organization_name} · Ticket {t.status} · Escalations: {t.escalation_count}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Affected Organizations ({incident.organizations.length})
          </h2>
          {incident.organizations.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">No organizations explicitly associated.</p>
          ) : (
            <ul className="space-y-1.5 text-sm text-slate-700 dark:text-slate-300">
              {incident.organizations.map((org) => (
                <li key={org.id} className="rounded bg-slate-50 dark:bg-slate-800/50 px-3 py-1.5">
                  {org.organization_name} ({org.organization_slug})
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {canManage && (
          <form
            onSubmit={handleAddNote}
            className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Internal Investigation Note (Not Customer-Visible)
            </h2>
            <input
              required
              minLength={2}
              value={noteSummary}
              onChange={(e) => setNoteSummary(e.target.value)}
              placeholder="Note summary"
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
            <textarea
              required
              rows={3}
              value={noteBody}
              onChange={(e) => setNoteBody(e.target.value)}
              placeholder="Internal engineering findings..."
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white"
            >
              Add Internal Note
            </button>
          </form>
        )}

        {canPublishCust && incident.organizations.length > 0 && (
          <form
            onSubmit={handlePublishCustomerUpdate}
            className="space-y-3 rounded-lg border border-amber-200 bg-amber-50/40 p-4 shadow-sm dark:border-amber-900/60 dark:bg-amber-950/20"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Publish Customer-Visible Update
            </h2>
            <input
              required
              minLength={3}
              value={custTitle}
              onChange={(e) => setCustTitle(e.target.value)}
              placeholder="Customer announcement title"
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm"
            />
            <textarea
              required
              minLength={3}
              rows={3}
              value={custBody}
              onChange={(e) => setCustBody(e.target.value)}
              placeholder="Sanitized customer-facing status update..."
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm"
            />
            <label className="flex items-center gap-2 text-xs font-medium text-amber-900">
              <input
                type="checkbox"
                checked={confirmCustVisible}
                onChange={(e) => setConfirmCustVisible(e.target.checked)}
              />
              I confirm this update is sanitized and safe for selected customer organizations
            </label>
            <button
              type="submit"
              disabled={!confirmCustVisible || selectedOrgs.length === 0}
              className="rounded-md bg-amber-700 px-3.5 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Publish Customer Announcement
            </button>
          </form>
        )}
      </div>

      <section className="space-y-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Post-Incident Review (PIR)</h2>
          {incident.post_incident_review && (
            <span className="rounded bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-semibold uppercase text-slate-800 dark:text-slate-200">
              {incident.post_incident_review.status}
            </span>
          )}
        </div>

        <form onSubmit={handleSavePir} className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <input
              required
              minLength={5}
              value={pirSummary}
              onChange={(e) => setPirSummary(e.target.value)}
              placeholder="Executive summary"
              className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
            <input
              required
              minLength={2}
              value={pirDetection}
              onChange={(e) => setPirDetection(e.target.value)}
              placeholder="Detection method"
              className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
            />
          </div>
          <textarea
            required
            minLength={3}
            rows={2}
            value={pirImpact}
            onChange={(e) => setPirImpact(e.target.value)}
            placeholder="Customer & service impact"
            className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
          />
          <textarea
            required
            minLength={3}
            rows={2}
            value={pirTimeline}
            onChange={(e) => setPirTimeline(e.target.value)}
            placeholder="Timeline summary"
            className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
          />
          <textarea
            rows={2}
            value={pirRootCause}
            onChange={(e) => setPirRootCause(e.target.value)}
            placeholder="Root cause analysis"
            className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
          />
          <div className="flex flex-wrap gap-2">
            {canManage && (
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white"
              >
                Save PIR Draft
              </button>
            )}
            {canManage && incident.post_incident_review?.status === 'draft' && (
              <button
                type="button"
                onClick={() => void submitIncidentPostmortem(incident.id).then(() => refresh())}
                className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-200"
              >
                Submit for Review
              </button>
            )}
            {canReviewPir && incident.post_incident_review?.status === 'in_review' && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    void reviewIncidentPostmortem(incident.id, { decision: 'approved' }).then(() =>
                      refresh(),
                    )
                  }
                  className="rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white"
                >
                  Approve PIR
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void reviewIncidentPostmortem(incident.id, { decision: 'rejected' }).then(() =>
                      refresh(),
                    )
                  }
                  className="rounded-md bg-rose-700 px-3 py-1.5 text-sm font-medium text-white"
                >
                  Reject PIR
                </button>
              </>
            )}
            {canPublishPir && incident.post_incident_review?.status === 'approved' && (
              <button
                type="button"
                onClick={() => void publishIncidentPostmortem(incident.id).then(() => refresh())}
                className="rounded-md bg-zinc-900 px-3 py-1.5 text-sm font-medium text-zinc-50 hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
              >
                Publish PIR
              </button>
            )}
          </div>
        </form>

        {incident.post_incident_review && (
          <div className="border-t border-slate-200 dark:border-slate-800 pt-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Corrective Action Items</h3>
            <ul className="mt-2 space-y-1.5 text-sm">
              {incident.post_incident_review.actions.map((act) => (
                <li
                  key={act.id}
                  className="flex items-center justify-between rounded bg-slate-50 dark:bg-slate-800/50 px-3 py-1.5"
                >
                  <span>{act.title}</span>
                  <span className="text-xs uppercase text-slate-600 dark:text-slate-400">{act.status}</span>
                </li>
              ))}
            </ul>
            {canManage && (
              <form onSubmit={handleAddAction} className="mt-2 flex gap-2">
                <input
                  required
                  minLength={3}
                  value={actionTitle}
                  onChange={(e) => setActionTitle(e.target.value)}
                  placeholder="Add corrective action item..."
                  className="flex-1 rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm"
                />
                <button
                  type="submit"
                  className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm font-medium text-slate-800 dark:text-slate-200"
                >
                  Add Action
                </button>
              </form>
            )}
          </div>
        )}
      </section>

      <section className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Incident Timeline</h2>
        <ul className="space-y-2 text-sm">
          {incident.timeline.map((ev) => (
            <li key={ev.id} className="rounded border border-slate-100 bg-slate-50 dark:bg-slate-800/50 p-3">
              <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
                <span className="font-semibold uppercase text-slate-700 dark:text-slate-300">
                  {ev.event_type} · {ev.visibility}
                </span>
                <time>{new Date(ev.created_at).toLocaleString()}</time>
              </div>
              <p className="mt-1 font-medium text-slate-900 dark:text-slate-100">{ev.summary}</p>
              {ev.body && <p className="mt-1 text-slate-700 dark:text-slate-300">{ev.body}</p>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
