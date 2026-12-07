import { useCallback, useEffect, useState } from 'react';
import {
  ArrowRight,
  Clock,
  Inbox,
  RefreshCw,
  ShieldCheck,
  UserCheck,
  Users,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import {
  formatTicketTimestamp,
  TICKET_PRIORITY_LABELS,
  TICKET_PRIORITY_STYLES,
  TICKET_STATUS_LABELS,
  TICKET_STATUS_STYLES,
} from '@/features/portal/ticketDisplay';
import {
  getInternalWorkbenchSummary,
  listInternalTickets,
  type InternalTicketSummary,
  type InternalWorkbenchSummaryResponse,
} from '@/lib/apiClient';

export function InternalWorkbenchPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<InternalWorkbenchSummaryResponse | null>(null);
  const [myTickets, setMyTickets] = useState<InternalTicketSummary[]>([]);
  const [unassignedTickets, setUnassignedTickets] = useState<InternalTicketSummary[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const loadWorkbench = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const [summaryRes, myQueueRes, unassignedRes] = await Promise.all([
        getInternalWorkbenchSummary(signal),
        listInternalTickets({ view: 'my_queue', limit: 5, offset: 0 }, signal),
        listInternalTickets({ view: 'unassigned', limit: 5, offset: 0 }, signal),
      ]);
      setSummary(summaryRes);
      setMyTickets(myQueueRes.items);
      setUnassignedTickets(unassignedRes.items);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return;
      }
      setErrorMessage(
        err instanceof Error ? err.message : 'Unable to load PSE workbench summary.',
      );
    } finally {
      if (!signal?.aborted) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadWorkbench(controller.signal);
    return () => controller.abort();
  }, [loadWorkbench, reloadNonce]);

  if (!user) {
    return null;
  }

  const supportOrgs = user.support_organizations ?? [];

  const viewCards = [
    {
      label: 'My Queue',
      count: summary?.my_queue_count ?? 0,
      to: '/internal/tickets?view=my_queue',
      description: 'Tickets currently assigned to you',
      icon: UserCheck,
    },
    {
      label: 'Team Queue',
      count: summary?.team_queue_count ?? 0,
      to: '/internal/tickets?view=team_queue',
      description: 'All tickets in your granted organizations',
      icon: Users,
    },
    {
      label: 'Unassigned',
      count: summary?.unassigned_count ?? 0,
      to: '/internal/tickets?view=unassigned',
      description: 'Authorized tickets awaiting owner triage',
      icon: Inbox,
    },
    {
      label: 'Waiting on Customer',
      count: summary?.waiting_on_customer_count ?? 0,
      to: '/internal/tickets?view=waiting_on_customer',
      description: 'Awaiting customer confirmation or details',
      icon: Clock,
    },
    {
      label: 'Recently Updated (24h)',
      count: summary?.recently_updated_24h_count ?? 0,
      to: '/internal/tickets?view=recently_updated',
      description: 'Updated within the last 24 hours',
      icon: RefreshCw,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome, ${user.display_name}`}
        description="Prioritize assigned investigations, triage unassigned requests, and review recent updates across authorized customer organizations."
        meta={
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Product Support Engineer Workbench</span>
            <span className="text-slate-300 dark:text-slate-700">·</span>
            <span className="tabular-nums">{supportOrgs.length} active organization grant(s)</span>
          </div>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={() => setReloadNonce((n) => n + 1)}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {isLoading ? (
        <LoadingState label="Loading workbench queues..." />
      ) : errorMessage ? (
        <ErrorAlert
          title="Failed to load workbench"
          message={errorMessage}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {viewCards.map((card) => {
              const Icon = card.icon;
              return (
                <Link
                  key={card.label}
                  to={card.to}
                  className="group rounded-lg border border-slate-200 bg-white p-4 transition-colors hover:border-slate-400 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-600"
                >
                  <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                    <span className="text-xs font-medium">{card.label}</span>
                    <Icon
                      className="h-4 w-4 text-slate-400 transition-colors group-hover:text-slate-700 dark:text-slate-500 dark:group-hover:text-slate-200"
                      aria-hidden="true"
                    />
                  </div>
                  <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-950 dark:text-slate-50">
                    {card.count}
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {card.description}
                  </p>
                </Link>
              );
            })}
          </div>

          {supportOrgs.length === 0 ? (
            <EmptyState
              icon={Inbox}
              title="No active organization support grants"
              description="Customer tickets appear only after an administrator or support manager grants time-bounded access to an organization."
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    My Assigned Queue
                  </h2>
                  <Link
                    to="/internal/tickets?view=my_queue"
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 transition-colors hover:text-slate-950 dark:text-slate-400 dark:hover:text-slate-100"
                  >
                    View all
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
                {myTickets.length === 0 ? (
                  <p className="p-5 text-sm text-slate-500 dark:text-slate-400">
                    No tickets are currently assigned to you.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                    {myTickets.map((ticket) => (
                      <li
                        key={ticket.id}
                        className="px-5 py-3.5 transition-colors hover:bg-slate-50/70 dark:hover:bg-slate-800/40"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <Link
                              to={`/internal/tickets/${ticket.id}`}
                              className="text-sm font-medium text-slate-900 hover:underline dark:text-slate-100"
                            >
                              {ticket.title}
                            </Link>
                            <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                              <span className="font-mono">{ticket.reference}</span> ·{' '}
                              {ticket.organization_name} · {ticket.product_service}
                            </div>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            <span
                              className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${TICKET_PRIORITY_STYLES[ticket.priority]}`}
                            >
                              {TICKET_PRIORITY_LABELS[ticket.priority]}
                            </span>
                            <span
                              className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${TICKET_STATUS_STYLES[ticket.status]}`}
                            >
                              {TICKET_STATUS_LABELS[ticket.status]}
                            </span>
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Unassigned Triage
                  </h2>
                  <Link
                    to="/internal/tickets?view=unassigned"
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 transition-colors hover:text-slate-950 dark:text-slate-400 dark:hover:text-slate-100"
                  >
                    View all
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
                {unassignedTickets.length === 0 ? (
                  <p className="p-5 text-sm text-slate-500 dark:text-slate-400">
                    No unassigned tickets across your authorized organizations.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                    {unassignedTickets.map((ticket) => (
                      <li
                        key={ticket.id}
                        className="px-5 py-3.5 transition-colors hover:bg-slate-50/70 dark:hover:bg-slate-800/40"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <Link
                              to={`/internal/tickets/${ticket.id}`}
                              className="text-sm font-medium text-slate-900 hover:underline dark:text-slate-100"
                            >
                              {ticket.title}
                            </Link>
                            <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                              <span className="font-mono">{ticket.reference}</span> ·{' '}
                              {ticket.organization_name} · Updated{' '}
                              <span className="tabular-nums">
                                {formatTicketTimestamp(ticket.updated_at)}
                              </span>
                            </div>
                          </div>
                          <span
                            className={`inline-flex shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${TICKET_PRIORITY_STYLES[ticket.priority]}`}
                          >
                            {TICKET_PRIORITY_LABELS[ticket.priority]}
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
