import { useCallback, useEffect, useState } from 'react';
import { Building2, Plus, RefreshCw, Search, Ticket } from 'lucide-react';
import { Link } from 'react-router-dom';

import { Button, ButtonLink } from '@/components/ui/Button';
import { inputClassName, selectClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  PaginationBar,
  TableContainer,
  tableBodyClassName,
  tableHeadClassName,
  tableHeaderCellClassName,
  tableRowClassName,
} from '@/components/ui/Table';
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
  const [searchQuery, setSearchQuery] = useState('');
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

  const trimmedSearch = searchQuery.trim().toLowerCase();
  const visibleItems = trimmedSearch
    ? items.filter(
        (ticket) =>
          ticket.reference.toLowerCase().includes(trimmedSearch) ||
          ticket.title.toLowerCase().includes(trimmedSearch) ||
          ticket.product_service.toLowerCase().includes(trimmedSearch),
      )
    : items;

  const hasPrevious = offset > 0;
  const hasNext = offset + items.length < total;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = offset + items.length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Support Tickets"
        description="Track open support requests and submit new engineering issues for your organization."
        meta={
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
            <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{activeOrganization.name}</span>
            <span className="text-slate-300 dark:text-slate-700">·</span>
            <span className="font-mono">{activeOrganization.slug}</span>
          </div>
        }
        actions={
          <ButtonLink to="/portal/tickets/new" variant="primary" size="md">
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Ticket
          </ButtonLink>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-1 flex-wrap items-center gap-3">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="search"
              aria-label="Search tickets"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search reference, subject, product..."
              className={`${inputClassName} pl-8 text-xs`}
            />
          </div>

          {user.organizations.length > 1 && (
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
              <span>Organization:</span>
              <select
                aria-label="Organization"
                value={activeOrganization.id}
                onChange={(e) => {
                  setActiveOrganizationId(e.target.value);
                  setOffset(0);
                }}
                className={selectClassName}
              >
                {user.organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
            <span>Status:</span>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as TicketStatus | '');
                setOffset(0);
              }}
              className={selectClassName}
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.label} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={() => setReloadNonce((n) => n + 1)}
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh
        </Button>
      </div>

      {isLoading ? (
        <LoadingState label="Loading organization tickets..." />
      ) : errorMessage ? (
        <ErrorAlert
          title="Failed to load tickets"
          message={errorMessage}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : visibleItems.length === 0 ? (
        <EmptyState
          icon={Ticket}
          title={
            trimmedSearch
              ? 'No tickets match your search'
              : statusFilter
                ? 'No tickets match this status'
                : 'No support tickets yet'
          }
          description={
            trimmedSearch
              ? 'Try clearing your search query or adjusting the status filter to view organization tickets.'
              : statusFilter
                ? 'Try clearing the status filter to view all organization tickets.'
                : 'Submit your first support ticket to connect with NextTrace engineering.'
          }
          action={
            !statusFilter && !trimmedSearch ? (
              <ButtonLink to="/portal/tickets/new" variant="primary" size="md">
                <Plus className="h-4 w-4" aria-hidden="true" />
                Create Support Ticket
              </ButtonLink>
            ) : (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setStatusFilter('');
                  setSearchQuery('');
                  setOffset(0);
                }}
              >
                Clear filters
              </Button>
            )
          }
        />
      ) : (
        <TableContainer
          footer={
            <PaginationBar
              rangeStart={rangeStart}
              rangeEnd={rangeEnd}
              total={total}
              hasPrevious={hasPrevious}
              hasNext={hasNext}
              onPrevious={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              onNext={() => setOffset((prev) => prev + PAGE_SIZE)}
              itemLabel="tickets"
            />
          }
        >
          <table className="min-w-full text-left text-sm">
            <thead className={tableHeadClassName}>
              <tr>
                <th className={tableHeaderCellClassName}>Reference</th>
                <th className={tableHeaderCellClassName}>Subject</th>
                <th className={tableHeaderCellClassName}>Product / Service</th>
                <th className={tableHeaderCellClassName}>Impact</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Created</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {visibleItems.map((ticket) => (
                <tr key={ticket.id} className={tableRowClassName}>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-700 dark:text-slate-300">
                    <Link
                      to={`/portal/tickets/${ticket.id}`}
                      className="hover:text-slate-950 hover:underline dark:hover:text-white"
                    >
                      {ticket.reference}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/portal/tickets/${ticket.id}`}
                      className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                    >
                      {ticket.title}
                    </Link>
                    <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      {TICKET_CATEGORY_LABELS[ticket.category]}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-700 dark:text-slate-300">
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
                  <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    {formatTicketTimestamp(ticket.created_at)}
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
