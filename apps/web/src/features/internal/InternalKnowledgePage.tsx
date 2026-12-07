import { BookOpen, Plus, Search } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import {
  FormField,
  inputClassName,
  selectClassName,
  textareaClassName,
} from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  TableContainer,
  tableBodyClassName,
  tableHeadClassName,
  tableHeaderCellClassName,
  tableRowClassName,
} from '@/components/ui/Table';
import { useAuth } from '@/features/auth/AuthContext';
import {
  ArticleSummaryRead,
  ArticleType,
  createInternalArticle,
  KnowledgeVisibility,
  listInternalArticles,
} from '@/lib/apiClient';

const STATUS_BADGE: Record<string, string> = {
  draft:
    'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  in_review:
    'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800/70',
  approved:
    'bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800/70',
  published:
    'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70',
  archived:
    'bg-zinc-100 text-zinc-700 border-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:border-zinc-700',
  superseded:
    'bg-purple-50 text-purple-800 border-purple-200 dark:bg-purple-950/60 dark:text-purple-300 dark:border-purple-800/70',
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
      <PageHeader
        title="Knowledge Base"
        description="Version-controlled troubleshooting guides, known errors, and customer documentation."
        breadcrumbs={[
          { label: 'PSE Workbench', to: '/internal' },
          { label: 'Knowledge Base' },
        ]}
        actions={
          canManage ? (
            <Button
              variant="primary"
              size="md"
              onClick={() => setShowCreate((prev) => !prev)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Article Draft
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorAlert title="Knowledge Base error" message={error} />}

      {showCreate && canManage && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Create Knowledge Article Draft
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            <FormField label="Title" htmlFor="kb-title" required>
              <input
                id="kb-title"
                required
                minLength={3}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className={inputClassName}
              />
            </FormField>
            <FormField label="Visibility" htmlFor="kb-vis">
              <select
                id="kb-vis"
                value={visibility}
                onChange={(e) => setVisibility(e.target.value as KnowledgeVisibility)}
                className={`${selectClassName} w-full py-2`}
              >
                <option value="internal_only">Internal Only</option>
                <option value="customer_visible">Customer Visible (Requires Approval)</option>
              </select>
            </FormField>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            <FormField label="Article Type" htmlFor="kb-type">
              <select
                id="kb-type"
                value={articleType}
                onChange={(e) => setArticleType(e.target.value as ArticleType)}
                className={`${selectClassName} w-full py-2`}
              >
                <option value="troubleshooting_guide">Troubleshooting Guide</option>
                <option value="technical_reference">Technical Reference</option>
                <option value="known_error">Known Error</option>
                <option value="faq">FAQ</option>
                <option value="configuration_guide">Configuration Guide</option>
                <option value="resolution_guide">Resolution Guide</option>
                <option value="internal_procedure">Internal Procedure</option>
              </select>
            </FormField>
            <FormField label="Category" htmlFor="kb-cat" required>
              <input
                id="kb-cat"
                required
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className={inputClassName}
              />
            </FormField>
            <FormField label="Product / Service" htmlFor="kb-prod">
              <input
                id="kb-prod"
                value={productService}
                onChange={(e) => setProductService(e.target.value)}
                className={inputClassName}
              />
            </FormField>
          </div>
          <FormField label="Summary" htmlFor="kb-summary" required>
            <input
              id="kb-summary"
              required
              minLength={5}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className={inputClassName}
            />
          </FormField>
          <FormField label="Article Body" htmlFor="kb-body" required>
            <textarea
              id="kb-body"
              required
              minLength={10}
              rows={4}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className={textareaClassName}
            />
          </FormField>
          <FormField label="Tags (comma-separated)" htmlFor="kb-tags">
            <input
              id="kb-tags"
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
              className={inputClassName}
              placeholder="tls, gateway, 502"
            />
          </FormField>
          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
            <Button variant="secondary" size="sm" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={submitting}>
              {submitting ? 'Creating...' : 'Save Draft'}
            </Button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-3 rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
        <div className="relative min-w-[220px] flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400 dark:text-slate-500"
            aria-hidden="true"
          />
          <input
            aria-label="Search knowledge articles"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by reference, title, tag, or symptom..."
            className={`${inputClassName} py-1.5 pl-9`}
          />
        </div>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={selectClassName}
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
          className={selectClassName}
        >
          <option value="">All Visibilities</option>
          <option value="internal_only">Internal Only</option>
          <option value="customer_visible">Customer Visible</option>
          <option value="organization_restricted">Organization Restricted</option>
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading knowledge articles..." />
      ) : articles.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No matching articles found"
          description="Try adjusting your search query or status/visibility filters."
        />
      ) : (
        <TableContainer>
          <table className="min-w-full text-left text-sm">
            <thead className={tableHeadClassName}>
              <tr>
                <th className={tableHeaderCellClassName}>Article</th>
                <th className={tableHeaderCellClassName}>Visibility</th>
                <th className={tableHeaderCellClassName}>Latest Version</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Category</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {articles.map((art) => (
                <tr key={art.id} className={tableRowClassName}>
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/knowledge/${art.id}`}
                      className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                    >
                      <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                        {art.reference}
                      </span>{' '}
                      — {art.title}
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      {art.summary}
                    </p>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs font-medium capitalize text-slate-700 dark:text-slate-300">
                    {art.visibility.replace(/_/g, ' ')}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700 dark:text-slate-300">
                    v{art.latest_version_number}
                    {art.published_version_number && (
                      <span className="ml-1.5 text-xs text-emerald-700 dark:text-emerald-400">
                        (pub v{art.published_version_number})
                      </span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-semibold uppercase ${
                        STATUS_BADGE[art.latest_status] ?? STATUS_BADGE.draft
                      }`}
                    >
                      {art.latest_status.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600 dark:text-slate-400">
                    {art.category}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableContainer>
      )}
    </div>
  );
}
