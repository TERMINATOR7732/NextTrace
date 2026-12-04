import { Bell } from 'lucide-react';
import { useEffect, useState } from 'react';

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
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Service Incident Updates</h1>
        <p className="mt-1 text-sm text-slate-600">
          Published operational announcements affecting{' '}
          <span className="font-medium text-slate-900">
            {activeOrganization?.name ?? 'your organization'}
          </span>
          .
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading service announcements...
        </div>
      ) : updates.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
          <Bell className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-900">
            No active or recent incident announcements for your organization.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {updates.map((upd) => (
            <article
              key={upd.id}
              className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-800">
                    {upd.incident_reference}
                  </span>
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold uppercase text-amber-800">
                    {upd.incident_severity}
                  </span>
                  <span className="rounded bg-sky-100 px-2 py-0.5 text-xs font-medium capitalize text-sky-800">
                    {upd.status_snapshot}
                  </span>
                </div>
                <time className="text-xs text-slate-500">
                  {new Date(upd.published_at).toLocaleString()}
                </time>
              </div>
              <h2 className="mt-3 text-base font-semibold text-slate-900">{upd.title}</h2>
              <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{upd.body}</p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
