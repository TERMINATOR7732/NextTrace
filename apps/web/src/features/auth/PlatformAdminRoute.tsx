import { ShieldAlert } from 'lucide-react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { useAuth } from './AuthContext';

export function PlatformAdminRoute() {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
          Verifying Platform Administrator access...
        </p>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  const isPlatformAdmin =
    user.account_type === 'internal' && user.global_roles.includes('platform_admin');

  if (!isPlatformAdmin) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
      >
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400" />
          <div>
            <h1 className="text-base font-semibold">
              Forbidden — Platform Administrator Role Required
            </h1>
            <p className="mt-1 text-sm text-rose-800 dark:text-rose-300">
              Your account ({user.email}) does not hold the global Platform Administrator role
              required to access platform administration and operational diagnostics.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return <Outlet />;
}
