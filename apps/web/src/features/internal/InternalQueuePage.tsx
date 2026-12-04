import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Inbox,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import {
  formatTicketTimestamp,
  TICKET_PRIORITY_LABELS,
  TICKET_PRIORITY_STYLES,
  TICKET_STATUS_LABELS,
  TICKET_STATUS_STYLES,
} from '@/features/portal/ticketDisplay';
import {
  listInternalTickets,
  type InternalTicketSummary,
  type TicketPriority,
  type TicketStatus,
  type WorkbenchView,
} from '@/lib/apiClient';

const PAGE_SIZE = 15;

const WORKBENCH_VIEWS: Array<{ value: WorkbenchView; label: string }> = [
  { value: 'my_queue', label: 'My Queue' },
  { value: 'team_queue', label: 'Team Queue' },
  { value: 'unassigned', label: 'Unassigned' },
  { value: 'waiting_on_customer', label: 'Waiting on Customer' },
  { value: 'recently_updated', label: 'Recently Updated' },
];

const STATUS_OPTIONS: Array<{ value: TicketStatus | ''; label: string }> = [
  { value: '', label: 'All statuses' },
  { value: 'new', label: 'New' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'waiting_on_customer', label: 'Waiting on Customer' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
];

const PRIORITY_OPTIONS: Array<{ value: TicketPriority | ''; label: string }> = [
  { value: '', label: 'All priorities' },
  { value: 'low', label: 'Low' },
  { value: 'normal', label: 'Normal' },
  { value: 'high', label: 'High' },
  { value: 'urgent', label: 'Urgent' },
];

function parseViewParam(raw: string | null): WorkbenchView {
  if (
    raw === 'my_queue' ||
    raw === 'team_queue' ||
    raw === 'unassigned' ||
    raw === 'waiting_on_customer' ||
    raw === 'recently_updated'
  ) {
    return raw;
  }
  return 'team_queue';
}

export function InternalQueuePage() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeView = parseViewParam(searchParams.get('view'));

  const [organizationId, setOrganizationId] = useState('');
  const [statusFilter, setStatusFilter] = useState<TicketStatus | ''>('');
  const [priorityFilter, setPriorityFilter] = useState<TicketPriority | ''>('');
  const [productFilter, setProductFilter] = useState('');
  const [assignmentFilter, setAssignmentFilter] = useState<'all' | 'me' | 'unassigned'>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [offset, setOffset] = useState(0);

  const [items, setItems] = useState<InternalTicketSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const selectView = (view: WorkbenchView) => {
    setOffset(0);
    setSearchParams({ view });
  };

  const resetFilters = () => {
    setOrganizationId('');
    setStatusFilter('');
    setPriorityFilter('');
    setProductFilter('');
    setAssignmentFilter('all');
    setSearchQuery('');
    setOffset(0);
  };

  const loadQueue = useCallback(
    async (signal?: AbortSignal) => {
      if (!user) {
        return;
      }
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const res = await listInternalTickets(
          {
            view: activeView,
            ...(organizationId ? { organization_id: organizationId } : {}),
            status: statusFilter,
            priority: priorityFilter,
            ...(productFilter.trim() ? { product_service: productFilter.trim() } : {}),
            ...(assignmentFilter === 'me' ? { assigned_engineer_user_id: user.id } : {}),
            unassigned_only: assignmentFilter === 'unassigned',
            search: searchQuery,
            limit: PAGE_SIZE,
            offset,
          },
          signal,
        );
        setItems(res.items);
        setTotal(res.total);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load internal ticket queue.',
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [
      user,
      activeView,
      organizationId,
      statusFilter,
      priorityFilter,
      productFilter,
      assignmentFilter,
      searchQuery,
      offset,
    ],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadQueue(controller.signal);
    return () => controller.abort();
  }, [loadQueue, reloadNonce]);

  if (!user) {
    return null;
  }

  const supportOrgs = user.support_organizations ?? [];
  const hasPrevious = offset > 0;
  const hasNext = offset + items.length < total;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = offset + items.length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>Internal Support Engineering Workbench</span>
            <span className="text-slate-300">·</span>
            <span>{supportOrgs.length} authorized org(s)</span>
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
            Internal Ticket Queue
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Server-filtered queue strictly scoped to your active organization support grants.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Filters
          </button>
          <button
            type="button"
            onClick={() => setReloadNonce((n) => n + 1)}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Workbench Queue Views"
        className="flex flex-wrap gap-2 border-b border-slate-200 pb-3"
      >
        {WORKBENCH_VIEWS.map((view) => {
          const isActive = activeView === view.value;
          return (
            <button
              key={view.value}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => selectView(view.value)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                isActive
                  ? 'bg-slate-900 text-white'
                  : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              {view.label}
            </button>
          );
        })}
      </div>

      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-6">
        <label className="relative flex items-center lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 h-4 w-4 text-slate-400" />
          <input
            aria-label="Search tickets"
            type="search"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setOffset(0);
            }}
            placeholder="Search reference or title..."
            className="w-full rounded-md border border-slate-300 bg-white py-1.5 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
          />
        </label>

        <select
          aria-label="Filter by organization"
          value={organizationId}
          onChange={(e) => {
            setOrganizationId(e.target.value);
            setOffset(0);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
        >
          <option value="">All authorized orgs</option>
          {supportOrgs.map((org) => (
            <option key={org.id} value={org.id}>
              {org.name}
            </option>
          ))}
        </select>

        <input
          aria-label="Filter by product or service"
          type="text"
          value={productFilter}
          onChange={(e) => {
            setProductFilter(e.target.value);
            setOffset(0);
          }}
          placeholder="Product / service..."
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
        />

        <select
          aria-label="Filter by status"
          disabled={activeView === 'waiting_on_customer'}
          value={activeView === 'waiting_on_customer' ? 'waiting_on_customer' : statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as TicketStatus | '');
            setOffset(0);
          }}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none disabled:bg-slate-100 disabled:text-slate-500"
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.label} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <div className="flex gap-2">
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value as TicketPriority | '');
              setOffset(0);
            }}
            className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
          >
            {PRIORITY_OPTIONS.map((option) => (
              <option key={option.label} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by assignment"
            disabled={activeView === 'my_queue' || activeView === 'unassigned'}
            value={
              activeView === 'my_queue'
                ? 'me'
                : activeView === 'unassigned'
                  ? 'unassigned'
                  : assignmentFilter
            }
            onChange={(e) => {
              setAssignmentFilter(e.target.value as 'all' | 'me' | 'unassigned');
              setOffset(0);
            }}
            className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none disabled:bg-slate-100 disabled:text-slate-500"
          >
            <option value="all">All assignees</option>
            <option value="me">Assigned to me</option>
            <option value="unassigned">Unassigned</option>
          </select>
        </div>
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm text-slate-600">Loading authorized support queue...</p>
        </div>
      ) : errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div>
              <h2 className="text-sm font-semibold">Failed to load internal queue</h2>
              <p className="mt-1 text-sm text-rose-800">{errorMessage}</p>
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
      ) : items.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
          <Inbox className="mx-auto h-8 w-8 text-slate-400" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            {supportOrgs.length === 0
              ? 'No active organization support grants'
              : 'No tickets match your current filters'}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            {supportOrgs.length === 0
              ? 'An active OrganizationSupportGrant is required to view customer tickets.'
              : 'Reset filters or switch queue views to inspect other authorized tickets.'}
          </p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-4 py-3">Title</th>
                  <th className="px-4 py-3">Organization</th>
                  <th className="px-4 py-3">Product / Service</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Assignee</th>
                  <th className="px-4 py-3">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((ticket) => (
                  <tr key={ticket.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-700">
                      <Link
                        to={`/internal/tickets/${ticket.id}`}
                        className="hover:text-slate-950 hover:underline"
                      >
                        {ticket.reference}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        to={`/internal/tickets/${ticket.id}`}
                        className="font-medium text-slate-900 hover:underline"
                      >
                        {ticket.title}
                      </Link>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      {ticket.organization_name}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                      {ticket.product_service}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${TICKET_STATUS_STYLES[ticket.status]}`}
                      >
                        {TICKET_STATUS_LABELS[ticket.status]}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${TICKET_PRIORITY_STYLES[ticket.priority]}`}
                      >
                        {TICKET_PRIORITY_LABELS[ticket.priority]}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-700">
                      {ticket.assigned_engineer_display_name ?? 'Unassigned'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {formatTicketTimestamp(ticket.updated_at)}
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
