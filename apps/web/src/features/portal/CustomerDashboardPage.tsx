import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Building2,
  ChevronLeft,
  ChevronRight,
  Plus,
  RefreshCw,
  Ticket,
} from 'lucide-react';
import { Link } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  listOrganizationTickets,
  type CustomerTicketSummary,
  type TicketStatus,
} from '@/lib/apiClient';
import {
  formatTicketTimestamp,
  TICKET_CATEGORY_LABELS,
  TICKET_IMPACT_LABELS,
  TICKET_IMPACT_STYLES,
  TICKET_STATUS_LABELS,
  TICKET_STATUS_STYLES,
} from './ticketDisplay';

const PAGE_SIZE = 10;

const STATUS_OPTIONS: Array<{ value: TicketStatus | ''; label: string }> = [
  { value: '', label: 'All statuses' },
  { value: 'new', label: 'New' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'waiting_on_customer', label: 'Waiting on Customer' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
];

export function CustomerDashboardPage() {
  const { user, activeOrganization, setActiveOrganizationId } = useAuth();
  const [statusFilter, setStatusFilter] = useState<TicketStatus | ''>('');
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<CustomerTicketSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const loadTickets = useCallback(
    async (signal?: AbortSignal) => {
      if (!activeOrganization) {
        return;
      }
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const res = await listOrganizationTickets(
          activeOrganization.id,
          { status: statusFilter, limit: PAGE_SIZE, offset },
          signal,
        );
        setItems(res.items);
        setTotal(res.total);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load support tickets.',
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [activeOrganization, statusFilter, offset],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadTickets(controller.signal);
    return () => controller.abort();
  }, [loadTickets, reloadNonce]);

  if (!activeOrganization || !user) {
    return null;
  }

  const hasPrevious = offset > 0;
  const hasNext = offset + items.length < total;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = offset + items.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Building2 className="h-3.5 w-3.5" />
            <span>{activeOrganization.name}</span>
            <span className="text-slate-300">·</span>
            <span className="font-mono">{activeOrganization.slug}</span>
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
            Support Tickets
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Track open support requests and submit new engineering issues for your organization.
          </p>
        </div>

        <Link
          to="/portal/tickets/new"
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800"
        >
          <Plus className="h-4 w-4" />
          New Ticket
        </Link>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          {user.organizations.length > 1 && (
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <span className="font-medium">Organization:</span>
              <select
                aria-label="Organization"
                value={activeOrganization.id}
                onChange={(e) => {
                  setActiveOrganizationId(e.target.value);
                  setOffset(0);
                }}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              >
                {user.organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <span className="font-medium">Status:</span>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as TicketStatus | '');
                setOffset(0);
              }}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.label} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <button
          type="button"
          onClick={() => setReloadNonce((n) => n + 1)}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm text-slate-600">Loading organization tickets...</p>
        </div>
      ) : errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div className="flex-1">
              <h2 className="text-sm font-semibold">Failed to load tickets</h2>
              <p className="mt-1 text-sm text-rose-800">{errorMessage}</p>
              <button
                type="button"
                onClick={() => setReloadNonce((n) => n + 1)}
                className="mt-3 inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
              >
                Retry
              </button>
            </div>
          </div>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
          <Ticket className="mx-auto h-8 w-8 text-slate-400" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            {statusFilter ? 'No tickets match this status' : 'No support tickets yet'}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            {statusFilter
              ? 'Try clearing the status filter to view all organization tickets.'
              : 'Submit your first support ticket to connect with NextTrace engineering.'}
          </p>
          {!statusFilter && (
            <Link
              to="/portal/tickets/new"
              className="mt-4 inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              <Plus className="h-4 w-4" />
              Create Support Ticket
            </Link>
          )}
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-4 py-3">Subject</th>
                  <th className="px-4 py-3">Product / Service</th>
                  <th className="px-4 py-3">Impact</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((ticket) => (
                  <tr key={ticket.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-700">
                      <Link
                        to={`/portal/tickets/${ticket.id}`}
                        className="hover:text-slate-950 hover:underline"
                      >
                        {ticket.reference}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        to={`/portal/tickets/${ticket.id}`}
                        className="font-medium text-slate-900 hover:underline"
                      >
                        {ticket.title}
                      </Link>
                      <div className="text-xs text-slate-500">
                        {TICKET_CATEGORY_LABELS[ticket.category]}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      {ticket.product_service}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${TICKET_IMPACT_STYLES[ticket.impact]}`}
                      >
                        {TICKET_IMPACT_LABELS[ticket.impact]}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${TICKET_STATUS_STYLES[ticket.status]}`}
                      >
                        {TICKET_STATUS_LABELS[ticket.status]}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {formatTicketTimestamp(ticket.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Showing {rangeStart}–{rangeEnd} of {total} tickets
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={!hasPrevious}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Previous
              </button>
              <button
                type="button"
                disabled={!hasNext}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
