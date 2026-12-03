import type {
  TicketCategory,
  TicketImpact,
  TicketPriority,
  TicketStatus,
} from '@/lib/apiClient';

export const TICKET_STATUS_LABELS: Record<TicketStatus, string> = {
  new: 'New',
  open: 'Open',
  in_progress: 'In Progress',
  waiting_on_customer: 'Waiting on Customer',
  resolved: 'Resolved',
  closed: 'Closed',
};

export const TICKET_STATUS_STYLES: Record<TicketStatus, string> = {
  new: 'bg-sky-50 text-sky-800 border-sky-200',
  open: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  in_progress: 'bg-amber-50 text-amber-800 border-amber-200',
  waiting_on_customer: 'bg-orange-50 text-orange-800 border-orange-200',
  resolved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  closed: 'bg-slate-100 text-slate-700 border-slate-200',
};

export const TICKET_IMPACT_LABELS: Record<TicketImpact, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

export const TICKET_IMPACT_STYLES: Record<TicketImpact, string> = {
  low: 'bg-slate-100 text-slate-700 border-slate-200',
  medium: 'bg-sky-50 text-sky-800 border-sky-200',
  high: 'bg-amber-50 text-amber-800 border-amber-200',
  critical: 'bg-rose-50 text-rose-800 border-rose-200',
};

export const TICKET_CATEGORY_LABELS: Record<TicketCategory, string> = {
  bug: 'Bug / Defect',
  configuration: 'Configuration',
  performance: 'Performance',
  security: 'Security',
  integration: 'Integration',
  question: 'Question',
};

export const TICKET_PRIORITY_LABELS: Record<TicketPriority, string> = {
  low: 'Low',
  normal: 'Normal',
  high: 'High',
  urgent: 'Urgent',
};

export const TICKET_PRIORITY_STYLES: Record<TicketPriority, string> = {
  low: 'bg-slate-100 text-slate-700 border-slate-200',
  normal: 'bg-sky-50 text-sky-800 border-sky-200',
  high: 'bg-amber-50 text-amber-800 border-amber-200',
  urgent: 'bg-rose-50 text-rose-800 border-rose-200',
};

export function formatTicketTimestamp(isoValue: string): string {
  const parsed = new Date(isoValue);
  if (Number.isNaN(parsed.getTime())) {
    return isoValue;
  }
  return parsed.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
