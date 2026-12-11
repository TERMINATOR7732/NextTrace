import { FormEvent, useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import { inputClassName, textareaClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import {
  archiveInternalArticle,
  ArticleDetailRead,
  getInternalArticleDetail,
  publishInternalArticle,
  reviewInternalArticle,
  submitInternalArticle,
  updateInternalArticleDraft,
} from '@/lib/apiClient';

export function InternalArticleDetailPage() {
  const { articleId } = useParams<{ articleId: string }>();
  const { user } = useAuth();
  const perms = user?.permissions ?? [];
  const canManage = perms.includes('support.knowledge.manage');
  const canReview = perms.includes('support.knowledge.review');
  const canPublish = perms.includes('support.knowledge.publish');

  const [article, setArticle] = useState<ArticleDetailRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editTitle, setEditTitle] = useState('');
  const [editSummary, setEditSummary] = useState('');
  const [editBody, setEditBody] = useState('');
  const [reviewNotes, setReviewNotes] = useState('');
  const [confirmCustomerPublish, setConfirmCustomerPublish] = useState(false);

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      if (!articleId) return;
      setLoading(true);
      try {
        const data = await getInternalArticleDetail(articleId, signal);
        setArticle(data);
        const latest = data.revisions[0];
        if (latest) {
          setEditTitle(latest.title);
          setEditSummary(latest.summary);
          setEditBody(latest.body);
        }
        setError(null);
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load article.');
        }
      } finally {
        setLoading(false);
      }
    },
    [articleId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  if (loading && !article) {
    return <LoadingState label="Loading article..." />;
  }

  if (!article) {
    return <ErrorAlert title="Article not found" message={error ?? 'Article not found.'} />;
  }

  const latest = article.revisions[0];

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const updated = await updateInternalArticleDraft(article.id, {
        title: editTitle,
        summary: editSummary,
        body: editBody,
      });
      setArticle(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save revision.');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={article.title}
        description={article.summary}
        breadcrumbs={[
          { label: 'PSE Workbench', to: '/internal' },
          { label: 'Knowledge Base', to: '/internal/knowledge' },
          { label: article.reference },
        ]}
        meta={
          <p className="font-mono text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {article.reference} · {article.visibility.replace(/_/g, ' ')} · v
            {article.latest_version_number} ({article.latest_status})
          </p>
        }
      />

      {error && <ErrorAlert title="Knowledge Base error" message={error} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {latest?.status === 'published'
                ? 'Edit (Creates New Draft Revision)'
                : 'Revision Content'}
            </h2>
            <form onSubmit={handleSaveEdit} className="mt-3 space-y-3">
              <input
                required
                disabled={!canManage || latest?.status === 'in_review' || latest?.status === 'approved'}
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                className={inputClassName}
              />
              <input
                required
                disabled={!canManage || latest?.status === 'in_review' || latest?.status === 'approved'}
                value={editSummary}
                onChange={(e) => setEditSummary(e.target.value)}
                className={inputClassName}
              />
              <textarea
                required
                rows={8}
                disabled={!canManage || latest?.status === 'in_review' || latest?.status === 'approved'}
                value={editBody}
                onChange={(e) => setEditBody(e.target.value)}
                className={textareaClassName}
              />
              {canManage &&
                latest &&
                latest.status !== 'in_review' &&
                latest.status !== 'approved' && (
                  <Button type="submit" variant="primary" size="sm">
                    {latest.status === 'published' ? 'Create New Draft Revision' : 'Save Draft'}
                  </Button>
                )}
            </form>
          </div>

          <section className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Version History ({article.revisions.length})
            </h2>
            <ul className="mt-3 divide-y divide-slate-200 text-sm dark:divide-slate-800">
              {article.revisions.map((rev) => (
                <li key={rev.id} className="py-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-900 dark:text-slate-100">
                      <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                        v{rev.version_number}
                      </span>{' '}
                      — {rev.title}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                      {rev.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    Author: {rev.author_name ?? rev.author_user_id}
                    {rev.reviewer_name ? ` · Reviewer: ${rev.reviewer_name}` : ''}
                    {rev.is_immutable ? ' · Immutable' : ''}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="space-y-4">
          <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Workflow Actions
            </h2>
            {canManage && latest?.status === 'draft' && (
              <Button
                variant="primary"
                size="md"
                className="w-full"
                onClick={() =>
                  void submitInternalArticle(article.id)
                    .then(setArticle)
                    .catch((e) => setError((e as Error).message))
                }
              >
                Submit for Review
              </Button>
            )}

            {canReview && latest?.status === 'in_review' && (
              <div className="space-y-2">
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Review notes..."
                  className={inputClassName}
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      void reviewInternalArticle(article.id, {
                        decision: 'approved',
                        ...(reviewNotes ? { review_notes: reviewNotes } : {}),
                      })
                        .then(setArticle)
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
                      void reviewInternalArticle(article.id, {
                        decision: 'rejected',
                        ...(reviewNotes ? { review_notes: reviewNotes } : {}),
                      })
                        .then(setArticle)
                        .catch((e) => setError((e as Error).message))
                    }
                  >
                    Reject
                  </Button>
                </div>
              </div>
            )}

            {canPublish && latest?.status === 'approved' && (
              <div className="space-y-2.5 rounded-md border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/60 dark:bg-amber-950/30">
                {article.visibility === 'customer_visible' && (
                  <label className="flex items-center gap-2 text-xs font-medium text-amber-900 dark:text-amber-200">
                    <input
                      type="checkbox"
                      checked={confirmCustomerPublish}
                      onChange={(e) => setConfirmCustomerPublish(e.target.checked)}
                    />
                    I confirm this article is sanitized for customer visibility
                  </label>
                )}
                <button
                  type="button"
                  disabled={
                    article.visibility === 'customer_visible' && !confirmCustomerPublish
                  }
                  onClick={() =>
                    void publishInternalArticle(article.id, {
                      confirm_customer_visible: confirmCustomerPublish,
                    })
                      .then(setArticle)
                      .catch((e) => setError((e as Error).message))
                  }
                  className="w-full rounded-md bg-zinc-900 px-3 py-2 text-sm font-medium text-zinc-50 transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
                >
                  Publish Article
                </button>
              </div>
            )}

            {canPublish && !article.is_archived && (
              <Button
                variant="secondary"
                size="sm"
                className="w-full"
                onClick={() =>
                  void archiveInternalArticle(article.id)
                    .then(setArticle)
                    .catch((e) => setError((e as Error).message))
                }
              >
                Archive Article
              </Button>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4 text-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Feedback &amp; Quality
            </h2>
            <p className="mt-2 tabular-nums text-slate-600 dark:text-slate-400">
              Helpful: {article.feedback_summary.helpful_count} · Not helpful:{' '}
              {article.feedback_summary.not_helpful_count}
            </p>
            <p className="mt-1 tabular-nums text-slate-600 dark:text-slate-400">
              Outdated reports: {article.feedback_summary.outdated_report_count} · Incorrect:{' '}
              {article.feedback_summary.incorrect_report_count}
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
