import { useCallback, useEffect, useState } from 'react';
import { Inbox, RefreshCw, RotateCcw, Search, ShieldCheck } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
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
      <PageHeader
        title="Internal Ticket Queue"
        description="Server-filtered queue strictly scoped to your active organization support grants."
        breadcrumbs={[
          { label: 'Workbench', to: '/internal' },
          { label: 'Ticket Queue' },
        ]}
        meta={
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Internal Support Engineering Workbench</span>
            <span className="text-slate-300 dark:text-slate-700">·</span>
            <span className="tabular-nums">{supportOrgs.length} authorized org(s)</span>
          </div>
        }
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={resetFilters}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset Filters
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setReloadNonce((n) => n + 1)}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Refresh
            </Button>
          </>
        }
      />

      <div
        role="tablist"
        aria-label="Workbench Queue Views"
        className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800"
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
                  ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950'
                  : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              {view.label}
            </button>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <label className="relative flex min-w-[220px] flex-1 items-center">
          <Search
            className="pointer-events-none absolute left-3 h-4 w-4 text-slate-400 dark:text-slate-500"
            aria-hidden="true"
          />
          <input
            aria-label="Search tickets"
            type="search"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setOffset(0);
            }}
            placeholder="Search reference or title..."
            className={`${inputClassName} py-1.5 pl-9`}
          />
        </label>

        <select
          aria-label="Filter by organization"
          value={organizationId}
          onChange={(e) => {
            setOrganizationId(e.target.value);
            setOffset(0);
          }}
          className={`${selectClassName} min-w-[160px]`}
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
          className={`${inputClassName} w-auto min-w-[160px] py-1.5`}
        />

        <select
          aria-label="Filter by status"
          disabled={activeView === 'waiting_on_customer'}
          value={activeView === 'waiting_on_customer' ? 'waiting_on_customer' : statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as TicketStatus | '');
            setOffset(0);
          }}
          className={`${selectClassName} min-w-[140px]`}
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.label} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by priority"
          value={priorityFilter}
          onChange={(e) => {
            setPriorityFilter(e.target.value as TicketPriority | '');
            setOffset(0);
          }}
          className={`${selectClassName} min-w-[130px]`}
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
          className={`${selectClassName} min-w-[140px]`}
        >
          <option value="all">All assignees</option>
          <option value="me">Assigned to me</option>
          <option value="unassigned">Unassigned</option>
        </select>
      </div>

      {isLoading ? (
        <LoadingState label="Loading authorized support queue..." />
      ) : errorMessage ? (
        <ErrorAlert
          title="Failed to load internal queue"
          message={errorMessage}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={Inbox}
          title={
            supportOrgs.length === 0
              ? 'No active organization support grants'
              : 'No tickets match your current filters'
          }
          description={
            supportOrgs.length === 0
              ? 'An active OrganizationSupportGrant is required to view customer tickets.'
              : 'Reset filters or switch queue views to inspect other authorized tickets.'
          }
          action={
            supportOrgs.length > 0 ? (
              <Button variant="secondary" size="sm" onClick={resetFilters}>
                Reset Filters
              </Button>
            ) : undefined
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
                <th className={tableHeaderCellClassName}>Title</th>
                <th className={tableHeaderCellClassName}>Organization</th>
                <th className={tableHeaderCellClassName}>Product / Service</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Priority</th>
                <th className={tableHeaderCellClassName}>Assignee</th>
                <th className={tableHeaderCellClassName}>Updated</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {items.map((ticket) => (
                <tr key={ticket.id} className={tableRowClassName}>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-700 dark:text-slate-300">
                    <Link
                      to={`/internal/tickets/${ticket.id}`}
                      className="hover:text-slate-950 hover:underline dark:hover:text-white"
                    >
                      {ticket.reference}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/tickets/${ticket.id}`}
                      className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                    >
                      {ticket.title}
                    </Link>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-700 dark:text-slate-300">
                    {ticket.organization_name}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600 dark:text-slate-400">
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
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-700 dark:text-slate-300">
                    {ticket.assigned_engineer_display_name ?? 'Unassigned'}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    {formatTicketTimestamp(ticket.updated_at)}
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
