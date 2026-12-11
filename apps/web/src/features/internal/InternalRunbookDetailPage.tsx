import { Play, ShieldAlert } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { Button, ButtonLink } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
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
    return <LoadingState label="Loading runbook..." />;
  }

  if (!runbook) {
    return <ErrorAlert title="Runbook not found" message={error ?? 'Runbook not found.'} />;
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
      <PageHeader
        title={runbook.title}
        description={runbook.description}
        breadcrumbs={[
          { label: 'PSE Workbench', to: '/internal' },
          { label: 'Runbooks', to: '/internal/runbooks' },
          { label: runbook.reference },
        ]}
        meta={
          <p className="font-mono text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {runbook.reference} · v{runbook.latest_version_number} ({runbook.latest_status})
          </p>
        }
        actions={
          <>
            {canExecute && runbook.current_published_revision_id && (
              <button
                type="button"
                onClick={() => void handleStartSession()}
                className="inline-flex items-center gap-2 rounded-md bg-emerald-700 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-800"
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                Start Execution Session
              </button>
            )}
            <ButtonLink to="/internal/runbooks" variant="secondary" size="md">
              Back
            </ButtonLink>
          </>
        }
      />

      {error && <ErrorAlert title="Runbook error" message={error} />}

      {latest?.safety_warnings && (
        <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Safety Warnings</p>
            <p className="mt-1">{latest.safety_warnings}</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Ordered Procedure Steps ({latest?.steps.length ?? 0})
          </h2>
          <ol className="space-y-3">
            {latest?.steps.map((step) => (
              <li
                key={step.id}
                className="rounded-md border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/50"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase text-slate-600 dark:text-slate-400">
                    Step <span className="font-mono">{step.step_order}</span> ·{' '}
                    {step.step_type.replace(/_/g, ' ')}
                  </span>
                  <span className="text-slate-500 dark:text-slate-400">
                    {step.is_mandatory ? 'Mandatory' : 'Optional'}
                  </span>
                </div>
                <p className="mt-1 font-medium text-slate-900 dark:text-slate-100">{step.title}</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-300">
                  {step.instructions}
                </p>
                {step.expected_result && (
                  <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                    <span className="font-medium text-slate-800 dark:text-slate-200">
                      Expected result:
                    </span>{' '}
                    {step.expected_result}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </section>

        <aside className="space-y-4">
          <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Review &amp; Publication
            </h2>
            {canManage && latest?.status === 'draft' && (
              <Button
                variant="primary"
                size="md"
                className="w-full"
                onClick={() =>
                  void submitInternalRunbook(runbook.id)
                    .then(setRunbook)
                    .catch((e) => setError((e as Error).message))
                }
              >
                Submit for Review
              </Button>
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
                  className="flex-1 rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-emerald-800"
                >
                  Approve
                </button>
                <Button
                  variant="destructive"
                  size="sm"
                  className="flex-1"
                  onClick={() =>
                    void reviewInternalRunbook(runbook.id, { decision: 'rejected' })
                      .then(setRunbook)
                      .catch((e) => setError((e as Error).message))
                  }
                >
                  Reject
                </Button>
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
                className="w-full rounded-md bg-zinc-900 px-3 py-2 text-sm font-medium text-zinc-50 transition-colors hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
              >
                Publish Runbook
              </button>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Version History ({runbook.revisions.length})
            </h2>
            <ul className="mt-2 space-y-2 text-xs text-slate-600 dark:text-slate-400">
              {runbook.revisions.map((rev) => (
                <li key={rev.id} className="flex items-center justify-between">
                  <span>
                    <span className="font-mono">v{rev.version_number}</span> (
                    {rev.author_name ?? 'author'})
                  </span>
                  <span className="font-semibold uppercase text-slate-800 dark:text-slate-200">
                    {rev.status}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  );
}
