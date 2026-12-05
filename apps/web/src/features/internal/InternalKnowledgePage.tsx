import { BookOpen, Plus, Search } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  ArticleSummaryRead,
  ArticleType,
  createInternalArticle,
  KnowledgeVisibility,
  listInternalArticles,
} from '@/lib/apiClient';

const STATUS_BADGE: Record<string, string> = {
  draft: 'bg-slate-100 text-slate-700',
  in_review: 'bg-amber-100 text-amber-800',
  approved: 'bg-sky-100 text-sky-800',
  published: 'bg-emerald-100 text-emerald-800',
  archived: 'bg-zinc-200 text-zinc-700',
  superseded: 'bg-purple-100 text-purple-800',
};

export function InternalKnowledgePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canManage = (user?.permissions ?? []).includes('support.knowledge.manage');

  const [articles, setArticles] = useState<ArticleSummaryRead[]>([]);
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [visibilityFilter, setVisibilityFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [body, setBody] = useState('');
  const [articleType, setArticleType] = useState<ArticleType>('troubleshooting_guide');
  const [category, setCategory] = useState('networking');
  const [productService, setProductService] = useState('');
  const [tagsText, setTagsText] = useState('');
  const [visibility, setVisibility] = useState<KnowledgeVisibility>('internal_only');
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const data = await listInternalArticles(
          {
            ...(query.trim() ? { q: query.trim() } : {}),
            ...(statusFilter ? { status: statusFilter } : {}),
            ...(visibilityFilter ? { visibility: visibilityFilter } : {}),
          },
          signal,
        );
        setArticles(data);
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load articles.');
        }
      } finally {
        setLoading(false);
      }
    },
    [query, statusFilter, visibilityFilter],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await createInternalArticle({
        title,
        summary,
        body,
        article_type: articleType,
        category,
        ...(productService.trim() ? { product_service: productService.trim() } : {}),
        tags: tagsText
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        visibility,
      });
      setShowCreate(false);
      navigate(`/internal/knowledge/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create article.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Knowledge Base</h1>
          <p className="mt-1 text-sm text-slate-600">
            Version-controlled troubleshooting guides, known errors, and customer documentation.
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" />
            New Article Draft
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {showCreate && canManage && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="text-base font-semibold text-slate-900">Create Knowledge Article Draft</h2>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700" htmlFor="kb-title">
                Title
              </label>
              <input
                id="kb-title"
                required
                minLength={3}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700" htmlFor="kb-vis">
                Visibility
              </label>
              <select
                id="kb-vis"
                value={visibility}
                onChange={(e) => setVisibility(e.target.value as KnowledgeVisibility)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="internal_only">Internal Only</option>
                <option value="customer_visible">Customer Visible (Requires Approval)</option>
              </select>
            </div>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-700" htmlFor="kb-type">
                Article Type
              </label>
              <select
                id="kb-type"
                value={articleType}
                onChange={(e) => setArticleType(e.target.value as ArticleType)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="troubleshooting_guide">Troubleshooting Guide</option>
                <option value="technical_reference">Technical Reference</option>
                <option value="known_error">Known Error</option>
                <option value="faq">FAQ</option>
                <option value="configuration_guide">Configuration Guide</option>
                <option value="resolution_guide">Resolution Guide</option>
                <option value="internal_procedure">Internal Procedure</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700" htmlFor="kb-cat">
                Category
              </label>
              <input
                id="kb-cat"
                required
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700" htmlFor="kb-prod">
                Product / Service
              </label>
              <input
                id="kb-prod"
                value={productService}
                onChange={(e) => setProductService(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700" htmlFor="kb-summary">
              Summary
            </label>
            <input
              id="kb-summary"
              required
              minLength={5}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700" htmlFor="kb-body">
              Article Body
            </label>
            <textarea
              id="kb-body"
              required
              minLength={10}
              rows={4}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700" htmlFor="kb-tags">
              Tags (comma-separated)
            </label>
            <input
              id="kb-tags"
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              placeholder="tls, gateway, 502"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {submitting ? 'Creating...' : 'Save Draft'}
            </button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            aria-label="Search knowledge articles"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by reference, title, tag, or symptom..."
            className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-sm"
          />
        </div>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="in_review">In Review</option>
          <option value="approved">Approved</option>
          <option value="published">Published</option>
          <option value="archived">Archived</option>
        </select>
        <select
          aria-label="Filter by visibility"
          value={visibilityFilter}
          onChange={(e) => setVisibilityFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="">All Visibilities</option>
          <option value="internal_only">Internal Only</option>
          <option value="customer_visible">Customer Visible</option>
          <option value="organization_restricted">Organization Restricted</option>
        </select>
      </div>

      {loading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading knowledge articles...
        </div>
      ) : articles.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
          <BookOpen className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-900">No matching articles found</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Article</th>
                <th className="px-4 py-3">Visibility</th>
                <th className="px-4 py-3">Latest Version</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Category</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {articles.map((art) => (
                <tr key={art.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/knowledge/${art.id}`}
                      className="font-medium text-slate-900 hover:underline"
                    >
                      {art.reference} — {art.title}
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-500">{art.summary}</p>
                  </td>
                  <td className="px-4 py-3 text-xs font-medium text-slate-700">
                    {art.visibility.replace(/_/g, ' ')}
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    v{art.latest_version_number}
                    {art.published_version_number && (
                      <span className="ml-1.5 text-xs text-emerald-700">
                        (pub v{art.published_version_number})
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded px-2 py-0.5 text-xs font-semibold uppercase ${
                        STATUS_BADGE[art.latest_status] ?? STATUS_BADGE.draft
                      }`}
                    >
                      {art.latest_status.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{art.category}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
