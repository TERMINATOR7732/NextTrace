import { useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Building2,
  Clock,
  Lock,
  MessageSquare,
  Send,
  UserCheck,
} from 'lucide-react';
import { useParams } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import { selectClassName, textareaClassName } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import { TicketKnowledgeSection } from '@/features/internal/TicketKnowledgeSection';
import {
  formatTicketTimestamp,
  TICKET_CATEGORY_LABELS,
  TICKET_IMPACT_LABELS,
  TICKET_IMPACT_STYLES,
  TICKET_PRIORITY_LABELS,
  TICKET_PRIORITY_STYLES,
  TICKET_STATUS_LABELS,
  TICKET_STATUS_STYLES,
} from '@/features/portal/ticketDisplay';
import {
  ApiError,
  assignInternalTicket,
  getInternalTicket,
  getTicketTimeline,
  listEligibleAssignees,
  postInternalTicketMessage,
  updateInternalTicketPriority,
  updateInternalTicketStatus,
  type InternalAssigneeSummary,
  type InternalTicketDetail,
  type TicketMessageVisibility,
  type TicketPriority,
  type TicketStatus,
  type TimelineEventRead,
} from '@/lib/apiClient';
import { InvestigationEvidenceSection } from './InvestigationEvidenceSection';
import { TicketDiagnosticsSection } from './TicketDiagnosticsSection';
import { TicketSlaPanel } from './TicketSlaPanel';

const STATUS_TRANSITIONS: Record<TicketStatus, TicketStatus[]> = {
  new: ['open'],
  open: ['in_progress'],
  in_progress: ['waiting_on_customer', 'resolved'],
  waiting_on_customer: ['in_progress', 'resolved'],
  resolved: ['open', 'closed'],
  closed: ['open'],
};

const PRIORITIES: TicketPriority[] = ['low', 'normal', 'high', 'urgent'];

export function InternalTicketWorkspacePage() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const { user } = useAuth();

  const [ticket, setTicket] = useState<InternalTicketDetail | null>(null);
  const [timeline, setTimeline] = useState<TimelineEventRead[]>([]);
  const [assignees, setAssignees] = useState<InternalAssigneeSummary[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isMutating, setIsMutating] = useState(false);

  const [selectedAssigneeId, setSelectedAssigneeId] = useState<string>('');
  const [selectedStatus, setSelectedStatus] = useState<TicketStatus>('open');
  const [selectedPriority, setSelectedPriority] = useState<TicketPriority>('normal');
  const [messageVisibility, setMessageVisibility] =
    useState<TicketMessageVisibility>('internal_note');
  const [messageBody, setMessageBody] = useState('');
  const [reloadNonce, setReloadNonce] = useState(0);

  const canManage = user?.permissions.includes('support.tickets.manage') ?? false;
  const isSupportManager = user?.global_roles.includes('support_manager') ?? false;
  const canWriteInternalNotes =
    canManage && (user?.permissions.includes('support.internal_notes.read') ?? false);
  const canExecuteDiagnostics =
    user?.permissions.includes('support.diagnostics.execute') ?? false;
  const canReadSla = user?.permissions.includes('support.sla.read') ?? false;
  const canManageSla = user?.permissions.includes('support.sla.manage') ?? false;

  useEffect(() => {
    if (!user) {
      setMessageBody('');
    }
  }, [user]);

  const syncControlsFromTicket = (detail: InternalTicketDetail) => {
    setTicket(detail);
    setSelectedAssigneeId(detail.assigned_engineer_user_id ?? '');
    setSelectedPriority(detail.priority);
    const nextStatuses = STATUS_TRANSITIONS[detail.status] ?? [];
    setSelectedStatus(nextStatuses[0] ?? detail.status);
  };

  useEffect(() => {
    if (!ticketId) {
      return;
    }
    const controller = new AbortController();
    setIsLoading(true);
    setErrorMessage(null);

    Promise.all([
      getInternalTicket(ticketId, controller.signal),
      getTicketTimeline(ticketId, { limit: 50, offset: 0 }, controller.signal).catch(() => null),
      canManage ? listEligibleAssignees(controller.signal) : Promise.resolve([]),
    ])
      .then(([detail, timelineRes, assigneeList]) => {
        syncControlsFromTicket(detail);
        setTimeline(
          timelineRes?.items ??
            detail.activity.map((a) => ({
              ...a,
              is_system_event: a.actor_user_id === null,
            })),
        );
        setAssignees(assigneeList);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load internal ticket workspace.',
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [ticketId, canManage, reloadNonce]);

  const availableNextStatuses = useMemo(() => {
    if (!ticket) {
      return [] as TicketStatus[];
    }
    const candidates = STATUS_TRANSITIONS[ticket.status] ?? [];
    if (ticket.status === 'closed' && !isSupportManager) {
      return [];
    }
    return candidates;
  }, [ticket, isSupportManager]);

  const handleAssignSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ticket || isMutating) {
      return;
    }
    setActionError(null);
    setIsMutating(true);
    try {
      const updated = await assignInternalTicket(
        ticket.id,
        selectedAssigneeId ? selectedAssigneeId : null,
      );
      syncControlsFromTicket(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to update assignment.');
    } finally {
      setIsMutating(false);
    }
  };

  const handleStatusSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ticket || isMutating || availableNextStatuses.length === 0) {
      return;
    }
    setActionError(null);
    setIsMutating(true);
    try {
      const updated = await updateInternalTicketStatus(ticket.id, selectedStatus);
      syncControlsFromTicket(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to update status.');
    } finally {
      setIsMutating(false);
    }
  };

  const handlePrioritySubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ticket || isMutating) {
      return;
    }
    setActionError(null);
    setIsMutating(true);
    try {
      const updated = await updateInternalTicketPriority(ticket.id, selectedPriority);
      syncControlsFromTicket(updated);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to update priority.');
    } finally {
      setIsMutating(false);
    }
  };

  const handleMessageSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ticket || isMutating) {
      return;
    }
    const trimmed = messageBody.trim();
    if (!trimmed) {
      setActionError('Message body must not be empty.');
      return;
    }
    setActionError(null);
    setIsMutating(true);
    try {
      await postInternalTicketMessage(ticket.id, messageVisibility, trimmed);
      setMessageBody('');
      const refreshed = await getInternalTicket(ticket.id);
      syncControlsFromTicket(refreshed);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to post message.');
    } finally {
      setIsMutating(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={ticket ? ticket.title : 'Ticket Workspace'}
        breadcrumbs={[
          { label: 'Workbench', to: '/internal' },
          { label: 'Ticket Queue', to: '/internal/tickets' },
          { label: 'Workspace' },
        ]}
        meta={
          ticket ? (
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="font-medium text-slate-700 dark:text-slate-300">
                {ticket.organization_name}
              </span>
              <span className="font-mono text-slate-400 dark:text-slate-500">
                ({ticket.organization_slug})
              </span>
              <span className="text-slate-300 dark:text-slate-700">·</span>
              <span className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                {ticket.reference}
              </span>
            </div>
          ) : undefined
        }
        actions={
          ticket ? (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${TICKET_STATUS_STYLES[ticket.status]}`}
              >
                {TICKET_STATUS_LABELS[ticket.status]}
              </span>
              <span
                className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${TICKET_PRIORITY_STYLES[ticket.priority]}`}
              >
                Priority: {TICKET_PRIORITY_LABELS[ticket.priority]}
              </span>
              <span
                className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${TICKET_IMPACT_STYLES[ticket.impact]}`}
              >
                Impact: {TICKET_IMPACT_LABELS[ticket.impact]}
              </span>
            </div>
          ) : undefined
        }
      />

      {isLoading ? (
        <LoadingState label="Loading internal ticket workspace..." />
      ) : errorMessage || !ticket ? (
        <ErrorAlert
          title="Unable to open ticket workspace"
          message={errorMessage ?? 'Ticket not found or outside authorized support scope.'}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <dl className="grid gap-4 sm:grid-cols-3">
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
                    Impact
                  </dt>
                  <dd className="mt-1 text-sm font-medium text-slate-900 dark:text-slate-100">
                    {TICKET_IMPACT_LABELS[ticket.impact]}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    Created
                  </dt>
                  <dd className="mt-1 text-xs tabular-nums text-slate-700 dark:text-slate-300">
                    {formatTicketTimestamp(ticket.created_at)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    Last Updated
                  </dt>
                  <dd className="mt-1 text-xs tabular-nums text-slate-700 dark:text-slate-300">
                    {formatTicketTimestamp(ticket.updated_at)}
                  </dd>
                </div>
              </dl>

              <div className="mt-5 border-t border-slate-200 pt-4 dark:border-slate-800">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Customer Problem Description
                </h2>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-800 dark:text-slate-200">
                  {ticket.description}
                </p>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
                <MessageSquare className="h-4 w-4 text-slate-500 dark:text-slate-400" />
                Engineering Notes &amp; Customer Replies
              </h2>

              <div className="mt-4 space-y-3">
                {ticket.messages.length === 0 ? (
                  <p className="text-sm text-slate-500 dark:text-slate-400">
                    No notes or replies recorded yet.
                  </p>
                ) : (
                  ticket.messages.map((msg) => {
                    const isInternal = msg.visibility === 'internal_note';
                    return (
                      <div
                        key={msg.id}
                        className={`rounded-md border p-4 ${
                          isInternal
                            ? 'border-amber-200 bg-amber-50/70 dark:border-amber-900/60 dark:bg-amber-950/30'
                            : 'border-zinc-200 bg-zinc-50/70 dark:border-zinc-700 dark:bg-zinc-800/40'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-900 dark:text-slate-100">
                              {msg.author_display_name}
                            </span>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-medium ${
                                isInternal
                                  ? 'border-amber-300 bg-amber-100 text-amber-900 dark:border-amber-800 dark:bg-amber-900/60 dark:text-amber-200'
                                  : 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800/70 dark:bg-emerald-950/50 dark:text-emerald-200'
                              }`}
                            >
                              {isInternal && <Lock className="h-3 w-3" />}
                              {isInternal ? 'Internal Note' : 'Customer Reply'}
                            </span>
                          </div>
                          <span className="tabular-nums text-slate-500 dark:text-slate-400">
                            {formatTicketTimestamp(msg.created_at)}
                          </span>
                        </div>
                        <p className="mt-2 whitespace-pre-wrap text-sm text-slate-800 dark:text-slate-200">
                          {msg.body}
                        </p>
                      </div>
                    );
                  })
                )}
              </div>

              {canManage && (
                <form
                  onSubmit={handleMessageSubmit}
                  className="mt-5 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800"
                >
                  <div className="flex flex-wrap items-center gap-4">
                    <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                      Visibility:
                    </span>
                    {canWriteInternalNotes && (
                      <label className="flex items-center gap-1.5 text-sm font-medium text-amber-900 dark:text-amber-300">
                        <input
                          type="radio"
                          name="visibility"
                          value="internal_note"
                          checked={messageVisibility === 'internal_note'}
                          onChange={() => setMessageVisibility('internal_note')}
                        />
                        Internal Note (Staff Only)
                      </label>
                    )}
                    <label className="flex items-center gap-1.5 text-sm font-medium text-emerald-900 dark:text-emerald-300">
                      <input
                        type="radio"
                        name="visibility"
                        value="customer_reply"
                        checked={messageVisibility === 'customer_reply'}
                        onChange={() => setMessageVisibility('customer_reply')}
                      />
                      Customer Reply (Visible to Customer)
                    </label>
                  </div>

                  <textarea
                    aria-label="Message body"
                    rows={4}
                    value={messageBody}
                    onChange={(e) => setMessageBody(e.target.value)}
                    placeholder={
                      messageVisibility === 'internal_note'
                        ? 'Write an internal engineering investigation note...'
                        : 'Write a customer-visible support response...'
                    }
                    className={textareaClassName}
                  />

                  {messageVisibility === 'internal_note' ? (
                    <p
                      role="note"
                      className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200"
                    >
                      Internal Note Mode — visible only to authorized support staff and never
                      exposed to customers.
                    </p>
                  ) : (
                    <p
                      role="note"
                      className="rounded-md border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-900 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200"
                    >
                      Customer Reply Mode — this response will be visible to the customer
                      organization on their portal ticket view.
                    </p>
                  )}

                  <div className="flex justify-end">
                    <Button type="submit" variant="primary" size="md" disabled={isMutating}>
                      <Send className="h-4 w-4" aria-hidden="true" />
                      {messageVisibility === 'internal_note'
                        ? 'Post Internal Note'
                        : 'Send Customer Reply'}
                    </Button>
                  </div>
                </form>
              )}
            </div>

            {canExecuteDiagnostics && (
              <TicketDiagnosticsSection
                ticketId={ticket.id}
                onDiagnosticUpdated={() => setReloadNonce((n) => n + 1)}
              />
            )}

            {canWriteInternalNotes && (
              <InvestigationEvidenceSection
                ticketId={ticket.id}
                canManage={canManage}
                onEvidenceMutated={() => setReloadNonce((n) => n + 1)}
              />
            )}

            {(user?.permissions ?? []).includes('support.knowledge.read') && (
              <TicketKnowledgeSection ticketId={ticket.id} ticketStatus={ticket.status} />
            )}
          </div>

          <div className="space-y-6">
            {actionError && <ErrorAlert title="Action failed" message={actionError} />}

            <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Workflow Controls
              </h2>

              <form onSubmit={handleAssignSubmit} className="space-y-2">
                <label
                  htmlFor="assignee-select"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Assigned Engineer
                </label>
                <div className="flex gap-2">
                  <select
                    id="assignee-select"
                    disabled={!canManage || isMutating}
                    value={selectedAssigneeId}
                    onChange={(e) => setSelectedAssigneeId(e.target.value)}
                    className={`${selectClassName} w-full`}
                  >
                    <option value="">Unassigned</option>
                    {assignees.map((engineer) => (
                      <option key={engineer.id} value={engineer.id}>
                        {engineer.display_name}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="submit"
                    variant="secondary"
                    size="sm"
                    disabled={!canManage || isMutating}
                    className="shrink-0"
                  >
                    Save
                  </Button>
                </div>
              </form>

              <form
                onSubmit={handleStatusSubmit}
                className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800"
              >
                <label
                  htmlFor="status-select"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Transition Status
                </label>
                <div className="flex gap-2">
                  <select
                    id="status-select"
                    disabled={!canManage || isMutating || availableNextStatuses.length === 0}
                    value={selectedStatus}
                    onChange={(e) => setSelectedStatus(e.target.value as TicketStatus)}
                    className={`${selectClassName} w-full`}
                  >
                    {availableNextStatuses.length === 0 ? (
                      <option value={ticket.status}>No transitions available</option>
                    ) : (
                      availableNextStatuses.map((nextStatus) => (
                        <option key={nextStatus} value={nextStatus}>
                          {TICKET_STATUS_LABELS[nextStatus]}
                        </option>
                      ))
                    )}
                  </select>
                  <Button
                    type="submit"
                    variant="secondary"
                    size="sm"
                    disabled={!canManage || isMutating || availableNextStatuses.length === 0}
                    className="shrink-0"
                  >
                    Apply
                  </Button>
                </div>
              </form>

              <form
                onSubmit={handlePrioritySubmit}
                className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800"
              >
                <label
                  htmlFor="priority-select"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Triage Priority
                </label>
                <div className="flex gap-2">
                  <select
                    id="priority-select"
                    disabled={!canManage || isMutating}
                    value={selectedPriority}
                    onChange={(e) => setSelectedPriority(e.target.value as TicketPriority)}
                    className={`${selectClassName} w-full`}
                  >
                    {PRIORITIES.map((item) => (
                      <option key={item} value={item}>
                        {TICKET_PRIORITY_LABELS[item]}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="submit"
                    variant="secondary"
                    size="sm"
                    disabled={!canManage || isMutating || selectedPriority === ticket.priority}
                    className="shrink-0"
                  >
                    Update
                  </Button>
                </div>
              </form>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <Clock className="h-4 w-4" aria-hidden="true" />
                Activity Timeline
              </h2>
              <ol className="mt-4 space-y-3">
                {timeline.map((event) => (
                  <li
                    key={event.id}
                    className="border-l-2 border-slate-200 pl-3 text-xs dark:border-slate-700"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        {event.is_system_event
                          ? 'System'
                          : (event.actor_display_name ?? 'Support Engineer')}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                          event.visibility === 'internal_only'
                            ? 'bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-200'
                            : 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                        }`}
                      >
                        {event.visibility === 'internal_only' ? 'Internal' : 'Customer'}
                      </span>
                    </div>
                    <p className="mt-0.5 text-slate-700 dark:text-slate-300">{event.summary}</p>
                    <p className="mt-0.5 text-[11px] tabular-nums text-slate-400 dark:text-slate-500">
                      {formatTicketTimestamp(event.created_at)}
                    </p>
                  </li>
                ))}
              </ol>
            </div>

            {canReadSla && (
              <TicketSlaPanel
                ticketId={ticket.id}
                canManageSla={canManageSla}
                reloadNonce={reloadNonce}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
