import { CheckCircle2, SkipForward, XCircle } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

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
    return <div className="p-6 text-sm text-slate-500">Loading execution session...</div>;
  }

  if (!session) {
    return (
      <div className="rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error ?? 'Session not found.'}
      </div>
    );
  }

  const isInProgress = session.status === 'in_progress';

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
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {session.runbook_reference} · Pinned v{session.runbook_version_number} · Status:{' '}
            {session.status}
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">{session.runbook_title}</h1>
          <p className="mt-1 text-xs text-slate-500">
            Guided operational checklist — user confirmations are recorded separately from
            system-verified validations.
          </p>
        </div>
        <Link
          to={`/internal/runbooks/${session.runbook_id}`}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          View Runbook
        </Link>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <ol className="space-y-4">
        {session.steps.map((step) => (
          <li
            key={step.id}
            className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase text-slate-500">
                Step {step.step_order} · {step.step_type.replace(/_/g, ' ')} ·{' '}
                {step.is_mandatory ? 'Mandatory' : 'Optional'}
              </span>
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-800">
                {step.status} ({step.validation_source})
              </span>
            </div>
            <h2 className="mt-1 text-base font-semibold text-slate-900">{step.title}</h2>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{step.instructions}</p>

            {step.expected_result && (
              <p className="mt-2 text-xs text-slate-600">
                <span className="font-medium">Expected:</span> {step.expected_result}
              </p>
            )}

            {isInProgress && step.status === 'pending' && (
              <div className="mt-3 space-y-2 border-t border-slate-100 pt-3">
                <input
                  value={stepNotes[step.step_order] ?? ''}
                  onChange={(e) =>
                    setStepNotes((prev) => ({ ...prev, [step.step_order]: e.target.value }))
                  }
                  placeholder="Step notes / reason (required if skipping or failing)..."
                  className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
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
                    className="inline-flex items-center gap-1.5 rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Confirm Step Complete
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      void validateRunbookStep(session.id, step.step_order, {
                        validation_result:
                          stepNotes[step.step_order] || 'Operator validated expected result',
                        validation_source: 'user_confirmed',
                      })
                        .then(setSession)
                        .catch((e) => setError((e as Error).message))
                    }
                    className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-800"
                  >
                    Record Validation
                  </button>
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
                      className="inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-900"
                    >
                      <SkipForward className="h-3.5 w-3.5" />
                      Skip Optional Step
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      void failRunbookStep(
                        session.id,
                        step.step_order,
                        stepNotes[step.step_order] || 'Step failed verification',
                      )
                        .then(setSession)
                        .catch((e) => setError((e as Error).message))
                    }
                    className="inline-flex items-center gap-1.5 rounded border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-800"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Mark Failed
                  </button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ol>

      {isInProgress && (
        <div className="grid gap-4 md:grid-cols-2">
          <form
            onSubmit={handleCompleteSession}
            className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900">Complete Session</h2>
            <input
              required
              minLength={3}
              value={outcomeSummary}
              onChange={(e) => setOutcomeSummary(e.target.value)}
              placeholder="Outcome summary..."
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
            >
              Finish Runbook Session
            </button>
          </form>

          <form
            onSubmit={handleCancelSession}
            className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
          >
            <h2 className="text-sm font-semibold text-slate-900">Cancel Session</h2>
            <input
              required
              minLength={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Cancellation reason..."
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="rounded-md border border-rose-300 px-4 py-1.5 text-sm font-medium text-rose-700"
            >
              Cancel Session
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
