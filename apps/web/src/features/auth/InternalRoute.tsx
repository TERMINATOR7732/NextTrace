import { ShieldAlert } from 'lucide-react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { ButtonLink } from '@/components/ui/Button';
import { useAuth } from './AuthContext';
import {
  hasAnyPermission,
  INTERNAL_WORKBENCH_PERMISSIONS,
  resolveDefaultRouteForUser,
} from './routeAccess';

interface InternalRouteProps {
  requiredAnyPermissions?: readonly string[];
  requiredRoleLabel?: string;
}

export function InternalRoute({
  requiredAnyPermissions = INTERNAL_WORKBENCH_PERMISSIONS,
  requiredRoleLabel = 'Internal Support Access Required',
}: InternalRouteProps) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center dark:border-zinc-800 dark:bg-zinc-900">
        <p className="text-sm font-medium text-zinc-600 dark:text-zinc-400">
          Verifying internal authorization...
        </p>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  const hasInternalAccess =
    user.account_type === 'internal' && hasAnyPermission(user, requiredAnyPermissions);

  if (!hasInternalAccess) {
    const recoveryRoute = resolveDefaultRouteForUser(user);
    return (
      <div
        role="alert"
        className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
      >
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400" />
          <div className="space-y-3">
            <div>
              <h1 className="text-base font-semibold">Forbidden — {requiredRoleLabel}</h1>
              <p className="mt-1 text-sm text-rose-800 dark:text-rose-300">
                Your account ({user.email}) does not hold the required permissions to open this
                workspace section.
              </p>
            </div>
            <div>
              <ButtonLink to={recoveryRoute} variant="secondary" size="sm">
                Return to Assigned Workspace
              </ButtonLink>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return <Outlet />;
}
