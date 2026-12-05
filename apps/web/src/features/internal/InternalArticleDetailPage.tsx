import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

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
    return <div className="p-6 text-sm text-slate-500">Loading article...</div>;
  }

  if (!article) {
    return (
      <div className="rounded-md border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error ?? 'Article not found.'}
      </div>
    );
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
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {article.reference} · {article.visibility.replace(/_/g, ' ')} · v
            {article.latest_version_number} ({article.latest_status})
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">{article.title}</h1>
          <p className="mt-1 text-sm text-slate-600">{article.summary}</p>
        </div>
        <Link
          to="/internal/knowledge"
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          Back to Knowledge Base
        </Link>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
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
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
              <input
                required
                disabled={!canManage || latest?.status === 'in_review' || latest?.status === 'approved'}
                value={editSummary}
                onChange={(e) => setEditSummary(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
              <textarea
                required
                rows={8}
                disabled={!canManage || latest?.status === 'in_review' || latest?.status === 'approved'}
                value={editBody}
                onChange={(e) => setEditBody(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
              {canManage &&
                latest &&
                latest.status !== 'in_review' &&
                latest.status !== 'approved' && (
                  <button
                    type="submit"
                    className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
                  >
                    {latest.status === 'published' ? 'Create New Draft Revision' : 'Save Draft'}
                  </button>
                )}
            </form>
          </div>

          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
              Version History ({article.revisions.length})
            </h2>
            <ul className="mt-3 divide-y divide-slate-200 text-sm">
              {article.revisions.map((rev) => (
                <li key={rev.id} className="py-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-900">
                      v{rev.version_number} — {rev.title}
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-700">
                      {rev.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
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
          <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">Workflow Actions</h2>
            {canManage && latest?.status === 'draft' && (
              <button
                type="button"
                onClick={() =>
                  void submitInternalArticle(article.id)
                    .then(setArticle)
                    .catch((e) => setError((e as Error).message))
                }
                className="w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white"
              >
                Submit for Review
              </button>
            )}

            {canReview && latest?.status === 'in_review' && (
              <div className="space-y-2">
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Review notes..."
                  className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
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
                    className="flex-1 rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      void reviewInternalArticle(article.id, {
                        decision: 'rejected',
                        ...(reviewNotes ? { review_notes: reviewNotes } : {}),
                      })
                        .then(setArticle)
                        .catch((e) => setError((e as Error).message))
                    }
                    className="flex-1 rounded-md bg-rose-700 px-3 py-1.5 text-sm font-medium text-white"
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            {canPublish && latest?.status === 'approved' && (
              <div className="space-y-2 rounded border border-amber-200 bg-amber-50 p-3">
                {article.visibility === 'customer_visible' && (
                  <label className="flex items-center gap-2 text-xs font-medium text-amber-900">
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
                  className="w-full rounded-md bg-indigo-700 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
                >
                  Publish Article
                </button>
              </div>
            )}

            {canPublish && !article.is_archived && (
              <button
                type="button"
                onClick={() =>
                  void archiveInternalArticle(article.id)
                    .then(setArticle)
                    .catch((e) => setError((e as Error).message))
                }
                className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700"
              >
                Archive Article
              </button>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm text-sm">
            <h2 className="font-semibold text-slate-900">Feedback & Quality</h2>
            <p className="mt-2 text-slate-600">
              Helpful: {article.feedback_summary.helpful_count} · Not helpful:{' '}
              {article.feedback_summary.not_helpful_count}
            </p>
            <p className="mt-1 text-slate-600">
              Outdated reports: {article.feedback_summary.outdated_report_count} · Incorrect:{' '}
              {article.feedback_summary.incorrect_report_count}
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
