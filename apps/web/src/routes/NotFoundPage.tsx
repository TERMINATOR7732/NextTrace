import { ButtonLink } from '@/components/ui/Button';

export function NotFoundPage() {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
      <p className="font-mono text-xs text-slate-500 dark:text-slate-400">404</p>
      <h1 className="mt-1 text-base font-semibold text-slate-950 dark:text-slate-50">
        Route not found
      </h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
        The requested route does not exist in this workspace.
      </p>
      <div className="mt-4">
        <ButtonLink to="/" variant="secondary" size="sm">
          Return to Home
        </ButtonLink>
      </div>
    </div>
  );
}
