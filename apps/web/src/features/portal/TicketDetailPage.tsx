import { useEffect, useState } from 'react';
import { Building2, UserCheck } from 'lucide-react';
import { useParams } from 'react-router-dom';

import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import { CustomerAttachmentsPanel } from './CustomerAttachmentsPanel';
import {
  ApiError,
  getOrganizationTicket,
  type CustomerTicketDetail,
} from '@/lib/apiClient';
import {
  formatTicketTimestamp,
  TICKET_CATEGORY_LABELS,
  TICKET_IMPACT_LABELS,
  TICKET_IMPACT_STYLES,
  TICKET_STATUS_LABELS,
  TICKET_STATUS_STYLES,
} from './ticketDisplay';

export function TicketDetailPage() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const { activeOrganization } = useAuth();
  const [ticket, setTicket] = useState<CustomerTicketDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    if (!activeOrganization || !ticketId) {
      return;
    }
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage(null);

    getOrganizationTicket(activeOrganization.id, ticketId, controller.signal)
      .then((detail) => {
        setTicket(detail);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        if (err instanceof ApiError && err.status === 404) {
          setErrorMessage('Ticket not found for your organization.');
        } else {
          setErrorMessage(
            err instanceof Error ? err.message : 'Unable to load ticket details.',
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [activeOrganization, ticketId, reloadNonce]);

  if (!activeOrganization) {
    return null;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={ticket ? ticket.title : 'Ticket Details'}
        breadcrumbs={[
          { label: 'Support Tickets', to: '/portal' },
          { label: 'Ticket Details' },
        ]}
        meta={
          ticket ? (
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{activeOrganization.name}</span>
              <span className="text-slate-300 dark:text-slate-700">·</span>
              <span className="font-mono font-medium text-slate-700 dark:text-slate-300">
                {ticket.reference}
              </span>
            </div>
          ) : undefined
        }
        actions={
          ticket ? (
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${TICKET_IMPACT_STYLES[ticket.impact]}`}
              >
                Impact: {TICKET_IMPACT_LABELS[ticket.impact]}
              </span>
              <span
                className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${TICKET_STATUS_STYLES[ticket.status]}`}
              >
                {TICKET_STATUS_LABELS[ticket.status]}
              </span>
            </div>
          ) : undefined
        }
      />

      {isLoading ? (
        <LoadingState label="Loading ticket details..." />
      ) : errorMessage || !ticket ? (
        <ErrorAlert
          title="Unable to display ticket"
          message={errorMessage ?? 'Ticket could not be loaded.'}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : (
        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Product / Service
                </dt>
                <dd className="mt-1 text-sm font-medium text-slate-900 dark:text-slate-100">
                  {ticket.product_service}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Category
                </dt>
                <dd className="mt-1 text-sm font-medium text-slate-900 dark:text-slate-100">
                  {TICKET_CATEGORY_LABELS[ticket.category]}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Assigned Engineer
                </dt>
                <dd className="mt-1 flex items-center gap-1.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                  <UserCheck className="h-4 w-4 text-slate-400 dark:text-slate-500" />
                  <span>{ticket.assigned_engineer_display_name ?? 'Unassigned'}</span>
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Created
                </dt>
                <dd className="mt-1 text-sm tabular-nums text-slate-700 dark:text-slate-300">
                  {formatTicketTimestamp(ticket.created_at)}
                </dd>
              </div>
            </dl>
          </div>

          <section className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Problem Description
            </h2>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-800 dark:text-slate-200">
              {ticket.description}
            </p>
            <div className="mt-5 border-t border-slate-200 pt-3 text-xs tabular-nums text-slate-500 dark:border-slate-800 dark:text-slate-400">
              Last updated: {formatTicketTimestamp(ticket.updated_at)}
              {ticket.resolved_at && ` · Resolved: ${formatTicketTimestamp(ticket.resolved_at)}`}
            </div>
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Support Updates &amp; Replies
            </h2>
            {ticket.customer_replies && ticket.customer_replies.length > 0 ? (
              <div className="mt-4 space-y-3">
                {ticket.customer_replies.map((reply) => (
                  <div
                    key={reply.id}
                    className="rounded-md border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/50"
                  >
                    <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
                      <span className="font-medium text-slate-900 dark:text-slate-100">
                        {reply.author_display_name}
                      </span>
                      <span className="tabular-nums">{formatTicketTimestamp(reply.created_at)}</span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800 dark:text-slate-200">
                      {reply.body}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                No support replies posted yet.
              </p>
            )}
          </section>

          <CustomerAttachmentsPanel
            organizationId={activeOrganization.id}
            ticketId={ticket.id}
          />
        </div>
      )}
    </div>
  );
}
