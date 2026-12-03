import { useEffect, useState } from 'react';
import { AlertCircle, ArrowLeft, Building2, UserCheck } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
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
      <div>
        <Link
          to="/portal"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Support Tickets
        </Link>
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm text-slate-600">Loading ticket details...</p>
        </div>
      ) : errorMessage || !ticket ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div>
              <h2 className="text-sm font-semibold">Unable to display ticket</h2>
              <p className="mt-1 text-sm text-rose-800">
                {errorMessage ?? 'Ticket could not be loaded.'}
              </p>
              <button
                type="button"
                onClick={() => setReloadNonce((n) => n + 1)}
                className="mt-3 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
              >
                Retry
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <Building2 className="h-3.5 w-3.5" />
                  <span>{activeOrganization.name}</span>
                  <span className="text-slate-300">·</span>
                  <span className="font-mono font-medium text-slate-700">{ticket.reference}</span>
                </div>
                <h1 className="mt-1.5 text-2xl font-semibold tracking-tight text-slate-900">
                  {ticket.title}
                </h1>
              </div>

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
            </div>

            <dl className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Product / Service
                </dt>
                <dd className="mt-1 text-sm font-medium text-slate-900">
                  {ticket.product_service}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Category
                </dt>
                <dd className="mt-1 text-sm font-medium text-slate-900">
                  {TICKET_CATEGORY_LABELS[ticket.category]}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Assigned Engineer
                </dt>
                <dd className="mt-1 flex items-center gap-1.5 text-sm font-medium text-slate-900">
                  <UserCheck className="h-4 w-4 text-slate-400" />
                  <span>{ticket.assigned_engineer_display_name ?? 'Unassigned'}</span>
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Created
                </dt>
                <dd className="mt-1 text-sm text-slate-700">
                  {formatTicketTimestamp(ticket.created_at)}
                </dd>
              </div>
            </dl>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
              Problem Description
            </h2>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
              {ticket.description}
            </p>
            <div className="mt-5 border-t border-slate-100 pt-3 text-xs text-slate-500">
              Last updated: {formatTicketTimestamp(ticket.updated_at)}
              {ticket.resolved_at && ` · Resolved: ${formatTicketTimestamp(ticket.resolved_at)}`}
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
              Support Updates &amp; Replies
            </h2>
            {ticket.customer_replies && ticket.customer_replies.length > 0 ? (
              <div className="mt-4 space-y-3">
                {ticket.customer_replies.map((reply) => (
                  <div
                    key={reply.id}
                    className="rounded-md border border-slate-200 bg-slate-50 p-4"
                  >
                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span className="font-medium text-slate-900">
                        {reply.author_display_name}
                      </span>
                      <span>{formatTicketTimestamp(reply.created_at)}</span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800">
                      {reply.body}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-500">
                No support replies posted yet.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
