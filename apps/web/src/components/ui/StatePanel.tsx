import { AlertCircle, Inbox, type LucideIcon } from 'lucide-react';
import { isValidElement, type ReactNode } from 'react';

import { Button } from './Button';

export function ErrorAlert({
  title,
  message,
  correlationId,
  onRetry,
}: {
  title?: string;
  message: string;
  correlationId?: string | null;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-200"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
      <div className="min-w-0 flex-1">
        {title && <h2 className="text-sm font-semibold">{title}</h2>}
        <p className={title ? 'mt-1 text-sm' : ''}>{message}</p>
        {correlationId && (
          <p className="mt-1 font-mono text-xs text-rose-700 dark:text-rose-300">
            Correlation ID: {correlationId}
          </p>
        )}
        {onRetry && (
          <div className="mt-3">
            <Button variant="destructive-outline" size="xs" onClick={onRetry}>
              Retry
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export function LoadingState({ label = 'Loading...' }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
    >
      {label}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  icon,
  action,
}: {
  title: string;
  description?: string;
  icon?: ReactNode | LucideIcon;
  action?: ReactNode;
}) {
  let renderedIcon: ReactNode = <Inbox className="h-7 w-7" aria-hidden="true" />;
  if (icon) {
    if (isValidElement(icon)) {
      renderedIcon = icon;
    } else if (typeof icon === 'function' || typeof icon === 'object') {
      const IconComp = icon as LucideIcon;
      renderedIcon = <IconComp className="h-7 w-7" aria-hidden="true" />;
    } else {
      renderedIcon = icon;
    }
  }

  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center dark:border-slate-700 dark:bg-slate-900">
      <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-md border border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400">
        {renderedIcon}
      </div>
      <p className="mt-3 text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</p>
      {description && (
        <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-slate-500 dark:text-slate-400">
          {description}
        </p>
      )}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
