import { FormEvent, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  getInternalProblemDetail,
  ProblemDetailRead,
  ProblemStatus,
  transitionInternalProblem,
  updateInternalProblem,
} from '@/lib/apiClient';

export function InternalProblemDetailPage() {
  const { problemId } = useParams<{ problemId: string }>();
  const { user } = useAuth();
  const canManage = (user?.permissions ?? []).includes('support.problems.manage');

  const [problem, setProblem] = useState<ProblemDetailRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [suspectedCause, setSuspectedCause] = useState('');
  const [confirmedCause, setConfirmedCause] = useState('');
  const [workaround, setWorkaround] = useState('');
  const [correctiveAction, setCorrectiveAction] = useState('');
  const [nextStatus, setNextStatus] = useState<ProblemStatus>('investigating');

  useEffect(() => {
    if (!problemId) return;
    const controller = new AbortController();
    setLoading(true);
    getInternalProblemDetail(problemId, controller.signal)
      .then((data) => {
        setProblem(data);
        setSuspectedCause(data.suspected_root_cause ?? '');
        setConfirmedCause(data.confirmed_root_cause ?? '');
        setWorkaround(data.workaround ?? '');
        setCorrectiveAction(data.permanent_corrective_action ?? '');
        setNextStatus(data.status);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load problem.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [problemId]);

  if (loading && !problem) {
    return <div className="p-6 text-sm text-slate-500 dark:text-slate-400">Loading problem details...</div>;
  }

  if (!problem) {
    return (
      <div className="rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200">
        {error ?? 'Problem not found.'}
      </div>
    );
  }

  const handleSaveAnalysis = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await updateInternalProblem(problem.id, {
        suspected_root_cause: suspectedCause,
        ...(confirmedCause.trim() ? { confirmed_root_cause: confirmedCause } : {}),
        workaround,
        permanent_corrective_action: correctiveAction,
      });
      setProblem(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update problem.');
    }
  };

  const handleTransition = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await transitionInternalProblem(problem.id, { status: nextStatus });
      setProblem(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to transition problem.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {problem.reference} · {problem.status.replace(/_/g, ' ')} · {problem.priority}
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900 dark:text-slate-100">{problem.title}</h1>
          <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">{problem.description}</p>
        </div>
        <Link
          to="/internal/problems"
          className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-700 dark:text-slate-300"
        >
          Back to Problems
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
        <div className="grid gap-6 lg:grid-cols-3">
          <form
            onSubmit={handleSaveAnalysis}
            className="space-y-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm lg:col-span-2"
          >
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Root Cause & Workaround</h2>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-susp">
                Suspected Root Cause (Unconfirmed Hypothesis)
              </label>
              <textarea
                id="prb-susp"
                rows={2}
                value={suspectedCause}
                onChange={(e) => setSuspectedCause(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-conf">
                Confirmed Root Cause
              </label>
              <textarea
                id="prb-conf"
                rows={2}
                value={confirmedCause}
                onChange={(e) => setConfirmedCause(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
              />
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-wa">
                  Known Error Workaround
                </label>
                <textarea
                  id="prb-wa"
                  rows={2}
                  value={workaround}
                  onChange={(e) => setWorkaround(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-pca">
                  Permanent Corrective Action
                </label>
                <textarea
                  id="prb-pca"
                  rows={2}
                  value={correctiveAction}
                  onChange={(e) => setCorrectiveAction(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>
            </div>
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
            >
              Save Analysis
            </button>
          </form>

          <form
            onSubmit={handleTransition}
            className="space-y-3 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm"
          >
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Problem Lifecycle</h2>
            <select
              aria-label="Target problem status"
              value={nextStatus}
              onChange={(e) => setNextStatus(e.target.value as ProblemStatus)}
              className="w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
            >
              <option value="new">New</option>
              <option value="investigating">Investigating</option>
              <option value="root_cause_identified">Root Cause Identified</option>
              <option value="known_error">Known Error</option>
              <option value="fix_in_progress">Fix In Progress</option>
              <option value="resolved">Resolved</option>
              <option value="closed">Closed</option>
            </select>
            <button
              type="submit"
              className="w-full rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white"
            >
              Transition Status
            </button>
          </form>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Linked Incidents ({problem.linked_incidents.length})
          </h2>
          <ul className="mt-2 space-y-2 text-sm">
            {problem.linked_incidents.map((inc) => (
              <li key={inc.incident_id} className="rounded bg-slate-50 dark:bg-slate-800/50 px-3 py-2">
                <Link
                  to={`/internal/incidents/${inc.incident_id}`}
                  className="font-medium text-slate-900 dark:text-slate-100 hover:underline"
                >
                  {inc.reference} — {inc.title}
                </Link>
                <span className="ml-2 text-xs uppercase text-slate-500 dark:text-slate-400">
                  {inc.severity} · {inc.status}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Linked Tickets ({problem.linked_tickets.length})
          </h2>
          <ul className="mt-2 space-y-2 text-sm">
            {problem.linked_tickets.map((t) => (
              <li key={t.link_id} className="rounded bg-slate-50 dark:bg-slate-800/50 px-3 py-2">
                <Link
                  to={`/internal/tickets/${t.ticket_id}`}
                  className="font-medium text-slate-900 dark:text-slate-100 hover:underline"
                >
                  {t.reference} — {t.title}
                </Link>
                <span className="ml-2 text-xs text-slate-500 dark:text-slate-400">
                  {t.organization_name} · SLA: {t.sla_status ?? 'none'}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
