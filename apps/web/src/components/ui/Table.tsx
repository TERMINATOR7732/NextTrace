import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { ReactNode } from 'react';

import { Button } from './Button';

interface TableContainerProps {
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}

export function TableContainer({ children, footer, className = '' }: TableContainerProps) {
  return (
    <div
      className={`overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 ${className}`.trim()}
    >
      <div className="overflow-x-auto">{children}</div>
      {footer ? (
        <div className="border-t border-slate-200 bg-slate-50/70 px-4 py-2.5 dark:border-slate-800 dark:bg-slate-900/80">
          {footer}
        </div>
      ) : null}
    </div>
  );
}

export const tableHeadClassName =
  'border-b border-slate-200 bg-slate-50/80 dark:border-slate-800 dark:bg-slate-800/50';

export const tableHeaderCellClassName =
  'px-4 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400';

export const tableBodyClassName = 'divide-y divide-slate-100 dark:divide-slate-800/80';

export const tableRowClassName =
  'transition-colors hover:bg-slate-50/70 dark:hover:bg-slate-800/40';

interface PaginationBarProps {
  rangeStart: number;
  rangeEnd: number;
  total: number;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  itemLabel?: string;
}

export function PaginationBar({
  rangeStart,
  rangeEnd,
  total,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  itemLabel = 'items',
}: PaginationBarProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600 dark:text-slate-400">
      <p className="tabular-nums">
        Showing <span className="font-medium text-slate-900 dark:text-slate-200">{rangeStart}</span>
        –<span className="font-medium text-slate-900 dark:text-slate-200">{rangeEnd}</span> of{' '}
        <span className="font-medium text-slate-900 dark:text-slate-200">{total}</span> {itemLabel}
      </p>
      <div className="flex items-center gap-2">
        <Button
          variant="secondary"
          size="xs"
          onClick={onPrevious}
          disabled={!hasPrevious}
        >
          <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Previous
        </Button>
        <Button variant="secondary" size="xs" onClick={onNext} disabled={!hasNext}>
          Next
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}
