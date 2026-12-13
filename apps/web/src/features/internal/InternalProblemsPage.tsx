import { GitBranch, Plus } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import { createInternalProblem, listInternalProblems, ProblemSummaryRead } from '@/lib/apiClient';

export function InternalProblemsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canManage = (user?.permissions ?? []).includes('support.problems.manage');

  const [problems, setProblems] = useState<ProblemSummaryRead[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [suspectedCause, setSuspectedCause] = useState('');
  const [workaround, setWorkaround] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    listInternalProblems(statusFilter ? { status: statusFilter } : undefined, controller.signal)
      .then((data) => {
        setProblems(data);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load problems.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [statusFilter]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await createInternalProblem({
        title,
        description,
        ...(suspectedCause ? { suspected_root_cause: suspectedCause } : {}),
        ...(workaround ? { workaround } : {}),
      });
      setShowCreate(false);
      navigate(`/internal/problems/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create problem.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900 dark:text-slate-100">Problem Management</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Track underlying root causes, known errors, workarounds, and recurring incident patterns.
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" />
            New Problem
          </button>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          {error}
        </div>
      )}

      {showCreate && canManage && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm"
        >
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Create Problem Record</h2>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-title">
              Title
            </label>
            <input
              id="prb-title"
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-desc">
              Description
            </label>
            <textarea
              id="prb-desc"
              required
              minLength={3}
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-suspected">
                Suspected Root Cause (Hypothesis)
              </label>
              <textarea
                id="prb-suspected"
                rows={2}
                value={suspectedCause}
                onChange={(e) => setSuspectedCause(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="prb-workaround">
                Workaround
              </label>
              <textarea
                id="prb-workaround"
                rows={2}
                value={workaround}
                onChange={(e) => setWorkaround(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-md border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-sm text-slate-700 dark:text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {submitting ? 'Creating...' : 'Create Problem'}
            </button>
          </div>
        </form>
      )}

      <div>
        <select
          aria-label="Filter problems by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="new">New</option>
          <option value="investigating">Investigating</option>
          <option value="root_cause_identified">Root Cause Identified</option>
          <option value="known_error">Known Error</option>
          <option value="fix_in_progress">Fix In Progress</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      {loading ? (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 text-sm text-slate-500 dark:text-slate-400">
          Loading problems...
        </div>
      ) : problems.length === 0 ? (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center">
          <GitBranch className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-900 dark:text-slate-100">No problems recorded</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800 text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-left text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3">Problem</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Root Cause</th>
                <th className="px-4 py-3">Workaround</th>
                <th className="px-4 py-3">Linked Incidents</th>
                <th className="px-4 py-3">Linked Tickets</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {problems.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/problems/${p.id}`}
                      className="font-medium text-slate-900 dark:text-slate-100 hover:underline"
                    >
                      {p.reference} — {p.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3 capitalize text-slate-700 dark:text-slate-300">
                    {p.status.replace(/_/g, ' ')}
                  </td>
                  <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                    {p.has_confirmed_root_cause ? 'Confirmed' : 'Pending'}
                  </td>
                  <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                    {p.has_workaround ? 'Available' : 'None'}
                  </td>
                  <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{p.linked_incident_count}</td>
                  <td className="px-4 py-3 text-slate-700 dark:text-slate-300">{p.linked_ticket_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
