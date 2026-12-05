import { BookOpen, Search, ThumbsDown, ThumbsUp } from 'lucide-react';
import { useEffect, useState } from 'react';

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
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Help & Knowledge Base</h1>
        <p className="mt-1 text-sm text-slate-600">
          Published troubleshooting guides and technical documentation.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <input
          aria-label="Search customer knowledge base"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search published help articles..."
          className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-sm"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-3">
          {loading ? (
            <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-500">
              Searching...
            </div>
          ) : articles.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
              <BookOpen className="mx-auto h-7 w-7 text-slate-400" />
              <p className="mt-2 text-sm text-slate-600">No published articles found.</p>
            </div>
          ) : (
            articles.map((art) => (
              <button
                key={art.id}
                type="button"
                onClick={() => void openArticle(art.id)}
                className="w-full rounded-lg border border-slate-200 bg-white p-4 text-left shadow-sm hover:border-slate-400"
              >
                <p className="text-xs font-semibold uppercase text-slate-500">
                  {art.reference} · {art.category}
                </p>
                <h2 className="mt-1 text-sm font-semibold text-slate-900">{art.title}</h2>
                <p className="mt-1 text-xs text-slate-600">{art.summary}</p>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2">
          {selected ? (
            <article className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
              <p className="text-xs font-semibold uppercase text-slate-500">
                {selected.reference} · v{selected.version_number}
              </p>
              <h2 className="text-xl font-semibold text-slate-900">{selected.title}</h2>
              <p className="text-sm text-slate-600">{selected.summary}</p>
              <div className="whitespace-pre-wrap border-t border-slate-200 pt-4 text-sm text-slate-800">
                {selected.body}
              </div>
              <div className="flex items-center gap-3 border-t border-slate-200 pt-4 text-sm">
                <span className="text-slate-600">Was this helpful?</span>
                <button
                  type="button"
                  onClick={() => void handleFeedback(true)}
                  className="inline-flex items-center gap-1.5 rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <ThumbsUp className="h-3.5 w-3.5" />
                  Yes ({selected.helpful_count})
                </button>
                <button
                  type="button"
                  onClick={() => void handleFeedback(false)}
                  className="inline-flex items-center gap-1.5 rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <ThumbsDown className="h-3.5 w-3.5" />
                  No ({selected.not_helpful_count})
                </button>
              </div>
            </article>
          ) : (
            <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              Select an article to read its full troubleshooting guide.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
