import { AlertTriangle, Building2 } from 'lucide-react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { useAuth } from './AuthContext';

export function ProtectedRoute() {
  const { user, isLoading, activeOrganization } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
        <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
          Verifying session...
        </p>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (user.account_type !== 'customer') {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-6 dark:border-amber-900/60 dark:bg-amber-950/40">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 text-amber-700 dark:text-amber-400" />
          <div>
            <h2 className="text-base font-semibold text-amber-950 dark:text-amber-200">
              Customer Portal Access Required
            </h2>
            <p className="mt-1 text-sm text-amber-800 dark:text-amber-300">
              You are signed in with an internal staff account ({user.email}). The M02 portal is
              scoped to customer organization members; the internal Support Engineering workbench
              will be introduced in a later milestone.
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (!activeOrganization) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start gap-3">
          <Building2 className="mt-0.5 h-5 w-5 text-slate-500 dark:text-slate-400" />
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              No Active Organization Membership
            </h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Your customer account does not currently have an active membership in any active
              organization. Contact your organization administrator.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return <Outlet />;
}
