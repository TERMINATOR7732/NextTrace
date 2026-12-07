import { CheckCircle2, Circle, SkipForward, XCircle } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';

import { Button, ButtonLink } from '@/components/ui/Button';
import { inputClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  cancelRunbookSession,
  completeRunbookSession,
  completeRunbookStep,
  failRunbookStep,
  getRunbookSession,
  RunbookSessionRead,
  skipRunbookStep,
  validateRunbookStep,
} from '@/lib/apiClient';

const DEFAULT_STEP_STYLE = {
  border: 'border-l-4 border-l-slate-300 dark:border-l-slate-700',
  badge:
    'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
};

const STEP_STATUS_STYLES: Record<string, { border: string; badge: string }> = {
  completed: {
    border: 'border-l-4 border-l-emerald-500',
    badge:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70',
  },
  validated: {
    border: 'border-l-4 border-l-emerald-500',
    badge:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70',
  },
  failed: {
    border: 'border-l-4 border-l-rose-500',
    badge:
      'bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800/70',
  },
  skipped: {
    border: 'border-l-4 border-l-amber-500',
    badge:
      'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70',
  },
  pending: DEFAULT_STEP_STYLE,
};

export function RunbookExecutionPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [session, setSession] = useState<RunbookSessionRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [stepNotes, setStepNotes] = useState<Record<number, string>>({});
  const [outcomeSummary, setOutcomeSummary] = useState('');
  const [cancelReason, setCancelReason] = useState('');

  useEffect(() => {
    if (!sessionId) return;
    const controller = new AbortController();
    setLoading(true);
    getRunbookSession(sessionId, controller.signal)
      .then((data) => {
        setSession(data);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load runbook session.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [sessionId]);

  if (loading && !session) {
    return <LoadingState label="Loading execution session..." />;
  }

  if (!session) {
    return <ErrorAlert title="Session not found" message={error ?? 'Session not found.'} />;
  }

  const isInProgress = session.status === 'in_progress';
  const steps = session.steps ?? [];
  const totalSteps = steps.length;
  const resolvedSteps = steps.filter((s) => s.status !== 'pending').length;
  const progressPct = totalSteps > 0 ? Math.round((resolvedSteps / totalSteps) * 100) : 0;

  const handleCompleteSession = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await completeRunbookSession(session.id, outcomeSummary);
      setSession(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not complete session.');
    }
  };

  const handleCancelSession = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await cancelRunbookSession(session.id, cancelReason);
      setSession(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel session.');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={session.runbook_title}
        description="Guided operational checklist — user confirmations are recorded separately from system-verified validations."
        breadcrumbs={[
          { label: 'PSE Workbench', to: '/internal' },
          { label: 'Runbooks', to: '/internal/runbooks' },
          { label: session.runbook_reference, to: `/internal/runbooks/${session.runbook_id}` },
          { label: 'Execution' },
        ]}
        meta={
          <p className="font-mono text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {session.runbook_reference} · Pinned v{session.runbook_version_number} · Status:{' '}
            {session.status}
          </p>
        }
        actions={
          <ButtonLink to={`/internal/runbooks/${session.runbook_id}`} variant="secondary" size="sm">
            View Runbook
          </ButtonLink>
        }
      />

      {error && <ErrorAlert title="Execution error" message={error} />}

      <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-slate-700 dark:text-slate-300">
            Execution Progress
          </span>
          <span className="font-mono tabular-nums text-slate-600 dark:text-slate-400">
            {resolvedSteps} / {totalSteps} steps ({progressPct}%)
          </span>
        </div>
        <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            className="h-full rounded-full bg-slate-900 transition-all dark:bg-slate-100"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      <ol className="space-y-4">
        {session.steps.map((step) => {
          const style = STEP_STATUS_STYLES[step.status] ?? DEFAULT_STEP_STYLE;
          return (
            <li
              key={step.id}
              className={`rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 ${style.border}`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
                  {step.status === 'completed' || step.status === 'validated' ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  ) : step.status === 'failed' ? (
                    <XCircle className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />
                  ) : step.status === 'skipped' ? (
                    <SkipForward className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  ) : (
                    <Circle className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
                  )}
                  Step <span className="font-mono">{step.step_order}</span> ·{' '}
                  {step.step_type.replace(/_/g, ' ')} ·{' '}
                  {step.is_mandatory ? 'Mandatory' : 'Optional'}
                </span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase ${style.badge}`}
                >
                  {step.status} ({step.validation_source})
                </span>
              </div>
              <h2 className="mt-1.5 text-base font-semibold text-slate-900 dark:text-slate-100">
                {step.title}
              </h2>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {step.instructions}
              </p>

              {step.expected_result && (
                <p className="mt-2 rounded bg-slate-50 px-3 py-1.5 text-xs text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                  <span className="font-medium text-slate-800 dark:text-slate-200">Expected:</span>{' '}
                  {step.expected_result}
                </p>
              )}

              {isInProgress && step.status === 'pending' && (
                <div className="mt-3 space-y-2.5 border-t border-slate-200 pt-3 dark:border-slate-800">
                  <input
                    value={stepNotes[step.step_order] ?? ''}
                    onChange={(e) =>
                      setStepNotes((prev) => ({ ...prev, [step.step_order]: e.target.value }))
                    }
                    placeholder="Step notes / reason (required if skipping or failing)..."
                    className={inputClassName}
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        void completeRunbookStep(
                          session.id,
                          step.step_order,
                          stepNotes[step.step_order],
                        )
                          .then(setSession)
                          .catch((e) => setError((e as Error).message))
                      }
                      className="inline-flex items-center gap-1.5 rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-emerald-800"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Confirm Step Complete
                    </button>
                    <Button
                      variant="secondary"
                      size="xs"
                      onClick={() =>
                        void validateRunbookStep(session.id, step.step_order, {
                          validation_result:
                            stepNotes[step.step_order] || 'Operator validated expected result',
                          validation_source: 'user_confirmed',
                        })
                          .then(setSession)
                          .catch((e) => setError((e as Error).message))
                      }
                    >
                      Record Validation
                    </Button>
                    {!step.is_mandatory && (
                      <button
                        type="button"
                        onClick={() =>
                          void skipRunbookStep(
                            session.id,
                            step.step_order,
                            stepNotes[step.step_order] || '',
                          )
                            .then(setSession)
                            .catch((e) => setError((e as Error).message))
                        }
                        className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-900 transition-colors hover:bg-amber-100 dark:border-amber-800/70 dark:bg-amber-950/50 dark:text-amber-200 dark:hover:bg-amber-950"
                      >
                        <SkipForward className="h-3.5 w-3.5" aria-hidden="true" />
                        Skip Optional Step
                      </button>
                    )}
                    <Button
                      variant="destructive-outline"
                      size="xs"
                      onClick={() =>
                        void failRunbookStep(
                          session.id,
                          step.step_order,
                          stepNotes[step.step_order] || 'Step failed verification',
                        )
                          .then(setSession)
                          .catch((e) => setError((e as Error).message))
                      }
                    >
                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                      Mark Failed
                    </Button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ol>

      {isInProgress && (
        <div className="grid gap-4 md:grid-cols-2">
          <form
            onSubmit={handleCompleteSession}
            className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Complete Session
            </h2>
            <input
              required
              minLength={3}
              value={outcomeSummary}
              onChange={(e) => setOutcomeSummary(e.target.value)}
              placeholder="Outcome summary..."
              className={inputClassName}
            />
            <Button type="submit" variant="primary" size="sm">
              Finish Runbook Session
            </Button>
          </form>

          <form
            onSubmit={handleCancelSession}
            className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Cancel Session
            </h2>
            <input
              required
              minLength={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Cancellation reason..."
              className={inputClassName}
            />
            <Button type="submit" variant="destructive-outline" size="sm">
              Cancel Session
            </Button>
          </form>
        </div>
      )}
    </div>
  );
}
