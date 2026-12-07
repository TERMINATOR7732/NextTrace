import { BookOpen, Search, ThumbsDown, ThumbsUp } from 'lucide-react';
import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/Button';
import { inputClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import {
  CustomerArticleDetailRead,
  CustomerArticleSummaryRead,
  getCustomerArticleDetail,
  listCustomerArticles,
  submitCustomerArticleFeedback,
} from '@/lib/apiClient';

export function CustomerKnowledgePage() {
  const { activeOrganization } = useAuth();
  const [articles, setArticles] = useState<CustomerArticleSummaryRead[]>([]);
  const [selected, setSelected] = useState<CustomerArticleDetailRead | null>(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeOrganization) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    listCustomerArticles(
      activeOrganization.id,
      query.trim() ? { q: query.trim() } : undefined,
      controller.signal,
    )
      .then((data) => {
        setArticles(data);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load articles.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [activeOrganization, query]);

  const openArticle = async (articleId: string) => {
    if (!activeOrganization) return;
    try {
      const detail = await getCustomerArticleDetail(activeOrganization.id, articleId);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load article.');
    }
  };

  const handleFeedback = async (isHelpful: boolean) => {
    if (!activeOrganization || !selected) return;
    try {
      const counts = await submitCustomerArticleFeedback(activeOrganization.id, selected.id, {
        is_helpful: isHelpful,
      });
      setSelected({ ...selected, ...counts });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to record feedback.');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Help & Knowledge Base"
        description="Published troubleshooting guides and technical documentation."
        breadcrumbs={[
          { label: 'Customer Portal', to: '/portal' },
          { label: 'Knowledge Base' },
        ]}
      />

      {error && <ErrorAlert title="Knowledge Base error" message={error} />}

      <div className="relative max-w-md">
        <Search
          className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400 dark:text-slate-500"
          aria-hidden="true"
        />
        <input
          aria-label="Search customer knowledge base"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search published help articles..."
          className={`${inputClassName} pl-9`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2.5">
          {loading ? (
            <LoadingState label="Searching articles..." />
          ) : articles.length === 0 ? (
            <EmptyState
              icon={BookOpen}
              title="No published articles found"
              description={
                query.trim()
                  ? 'Try broadening your search keywords.'
                  : 'No published help articles are available yet.'
              }
            />
          ) : (
            articles.map((art) => {
              const isSelected = selected?.id === art.id;
              return (
                <button
                  key={art.id}
                  type="button"
                  onClick={() => void openArticle(art.id)}
                  className={`w-full rounded-lg border p-4 text-left transition-colors ${
                    isSelected
                      ? 'border-slate-900 bg-slate-50 dark:border-slate-400 dark:bg-slate-800/70'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/40'
                  }`}
                >
                  <p className="font-mono text-[11px] font-semibold uppercase text-slate-500 dark:text-slate-400">
                    {art.reference} · {art.category}
                  </p>
                  <h2 className="mt-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {art.title}
                  </h2>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                    {art.summary}
                  </p>
                </button>
              );
            })
          )}
        </div>

        <div className="lg:col-span-2">
          {selected ? (
            <article className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <p className="font-mono text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
                {selected.reference} · v{selected.version_number}
              </p>
              <h2 className="text-xl font-semibold text-slate-950 dark:text-slate-50">
                {selected.title}
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400">{selected.summary}</p>
              <div className="whitespace-pre-wrap border-t border-slate-200 pt-4 text-sm leading-relaxed text-slate-800 dark:border-slate-800 dark:text-slate-200">
                {selected.body}
              </div>
              <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 pt-4 text-sm dark:border-slate-800">
                <span className="text-xs font-medium text-slate-600 dark:text-slate-400">
                  Was this helpful?
                </span>
                <Button variant="secondary" size="xs" onClick={() => void handleFeedback(true)}>
                  <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                  Yes ({selected.helpful_count})
                </Button>
                <Button variant="secondary" size="xs" onClick={() => void handleFeedback(false)}>
                  <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                  No ({selected.not_helpful_count})
                </Button>
              </div>
            </article>
          ) : (
            <EmptyState
              icon={BookOpen}
              title="Select an article"
              description="Choose an article from the list to read its full troubleshooting guide."
            />
          )}
        </div>
      </div>
    </div>
  );
}
