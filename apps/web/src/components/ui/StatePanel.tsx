import { AlertCircle, Inbox } from 'lucide-react';
import type { ReactNode } from 'react';

export function ErrorAlert({
  message,
  correlationId,
}: {
  message: string;
  correlationId?: string | null;
}) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-200"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
      <div className="min-w-0 flex-1">
        <p>{message}</p>
        {correlationId && (
          <p className="mt-1 font-mono text-xs text-rose-700 dark:text-rose-300">
            Correlation ID: {correlationId}
          </p>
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
}: {
  title: string;
  description?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
      <div className="mx-auto flex h-9 w-9 items-center justify-center text-slate-400 dark:text-slate-500">
        {icon ?? <Inbox className="h-7 w-7" />}
      </div>
      <p className="mt-2 text-sm font-medium text-slate-900 dark:text-slate-100">{title}</p>
      {description && (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{description}</p>
      )}
    </div>
  );
}
