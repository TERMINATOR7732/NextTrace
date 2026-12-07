import { BookOpen, Play, Sparkles } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import {
  inputClassName,
  selectClassName,
  textareaClassName,
} from '@/components/ui/FormControls';
import { ErrorAlert } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import {
  createArticleDraftFromTicket,
  getTicketKnowledgeSuggestions,
  KnowledgeVisibility,
  linkArticleToResource,
  startRunbookSession,
  TicketKnowledgeSuggestionsRead,
} from '@/lib/apiClient';

interface Props {
  ticketId: string;
  ticketStatus: string;
}

export function TicketKnowledgeSection({ ticketId, ticketStatus }: Props) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const perms = user?.permissions ?? [];
  const canManageKb = perms.includes('support.knowledge.manage');
  const canExecuteRunbooks = perms.includes('support.runbooks.execute');

  const [data, setData] = useState<TicketKnowledgeSuggestionsRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showDraftForm, setShowDraftForm] = useState(false);
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [resolutionSummary, setResolutionSummary] = useState('');
  const [visibility, setVisibility] = useState<KnowledgeVisibility>('internal_only');

  useEffect(() => {
    const controller = new AbortController();
    getTicketKnowledgeSuggestions(ticketId, controller.signal)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load knowledge suggestions.');
        }
      });
    return () => controller.abort();
  }, [ticketId]);

  const handleLinkArticle = async (articleId: string) => {
    try {
      await linkArticleToResource(articleId, { target_type: 'ticket', target_id: ticketId });
      const refreshed = await getTicketKnowledgeSuggestions(ticketId);
      setData(refreshed);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to link article.');
    }
  };

  const handleStartRunbook = async (runbookId: string) => {
    try {
      const session = await startRunbookSession(runbookId, { ticket_id: ticketId });
      navigate(`/internal/runbook-sessions/${session.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start runbook.');
    }
  };

  const handleDraftFromTicket = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await createArticleDraftFromTicket(ticketId, {
        title,
        summary,
        resolution_summary: resolutionSummary,
        visibility,
      });
      setShowDraftForm(false);
      navigate(`/internal/knowledge/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create draft article.');
    }
  };

  const isResolved = ticketStatus === 'resolved' || ticketStatus === 'closed';

  return (
    <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-slate-700 dark:text-slate-300" aria-hidden="true" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Knowledge &amp; Runbook Recommendations
          </h2>
        </div>
        {canManageKb && isResolved && (
          <Button
            variant="secondary"
            size="xs"
            onClick={() => setShowDraftForm((prev) => !prev)}
          >
            Draft KB Article from Resolution
          </Button>
        )}
      </div>

      {error && <ErrorAlert title="Knowledge suggestion error" message={error} />}

      {showDraftForm && (
        <form
          onSubmit={handleDraftFromTicket}
          className="space-y-2.5 rounded-md border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-800/50"
        >
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Creates a sanitized draft article (secrets/tokens automatically redacted; never
            auto-published).
          </p>
          <input
            required
            minLength={3}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Article title"
            className={inputClassName}
          />
          <input
            required
            minLength={5}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Short summary"
            className={inputClassName}
          />
          <textarea
            required
            minLength={10}
            rows={3}
            value={resolutionSummary}
            onChange={(e) => setResolutionSummary(e.target.value)}
            placeholder="Verified resolution steps (sanitized)..."
            className={textareaClassName}
          />
          <div className="flex items-center justify-between gap-2">
            <select
              value={visibility}
              onChange={(e) => setVisibility(e.target.value as KnowledgeVisibility)}
              className={`${selectClassName} text-xs`}
            >
              <option value="internal_only">Internal Only</option>
              <option value="customer_visible">Customer Visible (Requires Review)</option>
            </select>
            <Button type="submit" variant="primary" size="xs">
              Create Sanitized Draft
            </Button>
          </div>
        </form>
      )}

      {data && (
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Suggested Articles (Recommendations Only)
            </h3>
            {!data.suggested_articles?.length ? (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                No matching articles found.
              </p>
            ) : (
              <ul className="mt-2 space-y-2 text-sm">
                {data.suggested_articles.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-md border border-slate-200 p-2.5 dark:border-slate-800 dark:bg-slate-800/30"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Link
                        to={`/internal/knowledge/${item.id}`}
                        className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                      >
                        <BookOpen className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
                        <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                          {item.reference}
                        </span>{' '}
                        — {item.title}
                      </Link>
                      {canManageKb && (
                        <Button
                          variant="secondary"
                          size="xs"
                          onClick={() => void handleLinkArticle(item.id)}
                        >
                          Link
                        </Button>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      {item.match_reasons.join(' · ')}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Suggested Runbooks (Recommendations Only)
            </h3>
            {!data.suggested_runbooks?.length ? (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                No matching runbooks found.
              </p>
            ) : (
              <ul className="mt-2 space-y-2 text-sm">
                {data.suggested_runbooks.map((rb) => (
                  <li
                    key={rb.id}
                    className="rounded-md border border-slate-200 p-2.5 dark:border-slate-800 dark:bg-slate-800/30"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Link
                        to={`/internal/runbooks/${rb.id}`}
                        className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                      >
                        <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                          {rb.reference}
                        </span>{' '}
                        — {rb.title}
                      </Link>
                      {canExecuteRunbooks && (
                        <button
                          type="button"
                          onClick={() => void handleStartRunbook(rb.id)}
                          className="inline-flex items-center gap-1 rounded bg-emerald-700 px-2 py-0.5 text-xs font-medium text-white transition-colors hover:bg-emerald-800"
                        >
                          <Play className="h-3 w-3" aria-hidden="true" />
                          Run
                        </button>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      {rb.match_reasons.join(' · ')}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
