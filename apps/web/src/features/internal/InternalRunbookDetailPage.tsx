import { Play, ShieldAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  getInternalRunbookDetail,
  publishInternalRunbook,
  reviewInternalRunbook,
  RunbookDetailRead,
  startRunbookSession,
  submitInternalRunbook,
} from '@/lib/apiClient';

export function InternalRunbookDetailPage() {
  const { runbookId } = useParams<{ runbookId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const perms = user?.permissions ?? [];
  const canManage = perms.includes('support.runbooks.manage');
  const canReview = perms.includes('support.runbooks.review');
  const canExecute = perms.includes('support.runbooks.execute');

  const [runbook, setRunbook] = useState<RunbookDetailRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!runbookId) return;
    const controller = new AbortController();
    setLoading(true);
    getInternalRunbookDetail(runbookId, controller.signal)
      .then((data) => {
        setRunbook(data);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load runbook.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [runbookId]);

  if (loading && !runbook) {
    return <div className="p-6 text-sm text-slate-500">Loading runbook...</div>;
  }

  if (!runbook) {
    return (
      <div className="rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error ?? 'Runbook not found.'}
      </div>
    );
  }

  const latest = runbook.revisions[0];

  const handleStartSession = async () => {
    setError(null);
    try {
      const session = await startRunbookSession(runbook.id, {});
      navigate(`/internal/runbook-sessions/${session.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start session.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {runbook.reference} · v{runbook.latest_version_number} ({runbook.latest_status})
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">{runbook.title}</h1>
          <p className="mt-1 text-sm text-slate-600">{runbook.description}</p>
        </div>
        <div className="flex gap-2">
          {canExecute && runbook.current_published_revision_id && (
            <button
              type="button"
              onClick={() => void handleStartSession()}
              className="inline-flex items-center gap-2 rounded-md bg-emerald-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-emerald-800"
            >
              <Play className="h-4 w-4" />
              Start Execution Session
            </button>
          )}
          <Link
            to="/internal/runbooks"
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          >
            Back
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {latest?.safety_warnings && (
        <div className="flex items-start gap-2.5 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Safety Warnings</p>
            <p className="mt-1">{latest.safety_warnings}</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <h2 className="text-base font-semibold text-slate-900">
            Ordered Procedure Steps ({latest?.steps.length ?? 0})
          </h2>
          <ol className="space-y-3">
            {latest?.steps.map((step) => (
              <li key={step.id} className="rounded border border-slate-200 bg-slate-50 p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase text-slate-600">
                    Step {step.step_order} · {step.step_type.replace(/_/g, ' ')}
                  </span>
                  <span className="text-slate-500">
                    {step.is_mandatory ? 'Mandatory' : 'Optional'}
                  </span>
                </div>
                <p className="mt-1 font-medium text-slate-900">{step.title}</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">
                  {step.instructions}
                </p>
                {step.expected_result && (
                  <p className="mt-2 text-xs text-slate-600">
                    <span className="font-medium">Expected result:</span> {step.expected_result}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </section>

        <aside className="space-y-4">
          <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">Review & Publication</h2>
            {canManage && latest?.status === 'draft' && (
              <button
                type="button"
                onClick={() =>
                  void submitInternalRunbook(runbook.id)
                    .then(setRunbook)
                    .catch((e) => setError((e as Error).message))
                }
                className="w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white"
              >
                Submit for Review
              </button>
            )}
            {canReview && latest?.status === 'in_review' && (
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() =>
                    void reviewInternalRunbook(runbook.id, { decision: 'approved' })
                      .then(setRunbook)
                      .catch((e) => setError((e as Error).message))
                  }
                  className="flex-1 rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white"
                >
                  Approve
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void reviewInternalRunbook(runbook.id, { decision: 'rejected' })
                      .then(setRunbook)
                      .catch((e) => setError((e as Error).message))
                  }
                  className="flex-1 rounded-md bg-rose-700 px-3 py-1.5 text-sm font-medium text-white"
                >
                  Reject
                </button>
              </div>
            )}
            {canReview && latest?.status === 'approved' && (
              <button
                type="button"
                onClick={() =>
                  void publishInternalRunbook(runbook.id)
                    .then(setRunbook)
                    .catch((e) => setError((e as Error).message))
                }
                className="w-full rounded-md bg-indigo-700 px-3 py-2 text-sm font-medium text-white"
              >
                Publish Runbook
              </button>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">
              Version History ({runbook.revisions.length})
            </h2>
            <ul className="mt-2 space-y-2 text-xs text-slate-600">
              {runbook.revisions.map((rev) => (
                <li key={rev.id} className="flex items-center justify-between">
                  <span>
                    v{rev.version_number} ({rev.author_name ?? 'author'})
                  </span>
                  <span className="uppercase font-semibold">{rev.status}</span>
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
