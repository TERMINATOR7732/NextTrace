import { AlertTriangle, RotateCcw } from 'lucide-react';
import { isRouteErrorResponse, useNavigate, useRouteError } from 'react-router-dom';

import { Button, ButtonLink } from '@/components/ui/Button';

export function RouteErrorFallback() {
  const error = useRouteError();
  const navigate = useNavigate();

  let title = 'Something went wrong';
  let description =
    'An unexpected error occurred while rendering this view. Your session and data remain intact.';

  if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      title = 'Page not found';
      description = 'The requested route does not exist in this workspace.';
    } else if (error.status === 403) {
      title = 'Access restricted';
      description = 'You do not have permission to view this resource.';
    } else if (error.status >= 500) {
      title = 'Service temporarily unavailable';
      description = 'The application encountered a server error. Please retry shortly.';
    }
  } else if (import.meta.env.DEV && error instanceof Error) {
    // Log safe error name in development without exposing stack traces in the DOM.
    console.error('[NextTrace RouteError]', error.name);
  }

  return (
    <div
      role="alert"
      className="mx-auto my-8 max-w-lg rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300">
          <AlertTriangle className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="text-base font-semibold text-slate-950 dark:text-slate-50">{title}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{description}</p>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => navigate(0)}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reload View
            </Button>
            <ButtonLink to="/" variant="secondary" size="sm">
              Return to Home
            </ButtonLink>
          </div>
        </div>
      </div>
    </div>
  );
}
