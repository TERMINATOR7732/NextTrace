import { Bell } from 'lucide-react';
import { useEffect, useState } from 'react';

import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import { IncidentCustomerUpdateRead, listCustomerIncidentUpdates } from '@/lib/apiClient';

export function CustomerIncidentsPage() {
  const { activeOrganization } = useAuth();
  const [updates, setUpdates] = useState<IncidentCustomerUpdateRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeOrganization) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    listCustomerIncidentUpdates(activeOrganization.id, controller.signal)
      .then((data) => {
        setUpdates(data);
        setError(null);
      })
      .catch((err) => {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load incident updates.');
        }
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [activeOrganization]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Service Incident Updates"
        description={`Published operational announcements affecting ${activeOrganization?.name ?? 'your organization'}.`}
        breadcrumbs={[
          { label: 'Customer Portal', to: '/portal' },
          { label: 'Service Incidents' },
        ]}
      />

      {error && <ErrorAlert title="Unable to load incident updates" message={error} />}

      {loading ? (
        <LoadingState label="Loading service announcements..." />
      ) : updates.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="No active or recent incident announcements"
          description="There are currently no published operational incident updates for your organization."
        />
      ) : (
        <div className="space-y-4">
          {updates.map((upd) => (
            <article
              key={upd.id}
              className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold uppercase text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
                    {upd.incident_reference}
                  </span>
                  <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-semibold uppercase text-amber-800 dark:border-amber-800/70 dark:bg-amber-950/60 dark:text-amber-300">
                    {upd.incident_severity}
                  </span>
                  <span className="rounded border border-zinc-300 bg-zinc-100 px-2 py-0.5 text-xs font-medium capitalize text-zinc-800 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200">
                    {upd.status_snapshot}
                  </span>
                </div>
                <time className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
                  {new Date(upd.published_at).toLocaleString()}
                </time>
              </div>
              <h2 className="mt-3 text-base font-semibold text-slate-900 dark:text-slate-100">
                {upd.title}
              </h2>
              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {upd.body}
              </p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
