import { Activity, ArrowRight, Lock, ShieldCheck } from 'lucide-react';

import { Badge } from '@/components/Badge';
import { Panel } from '@/components/Panel';
import { ButtonLink } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { useAuth } from '@/features/auth/AuthContext';
import { resolveDefaultRouteForUser } from '@/features/auth/routeAccess';

interface PlatformCapabilityRow {
  area: string;
  domain: string;
  scope: string;
  state: 'Active';
}

const PLATFORM_CAPABILITIES: PlatformCapabilityRow[] = [
  {
    area: 'Identity & Isolation',
    domain: 'Sessions, RBAC & Multi-Tenant RLS',
    scope:
      'Argon2id authentication, HTTP-only session cookies with CSRF protection, PostgreSQL row-level security, and time-bounded support grants.',
    state: 'Active',
  },
  {
    area: 'Customer Operations',
    domain: 'Customer Support Portal',
    scope:
      'Organization-scoped ticket creation, customer-visible ticket timelines, secure attachments, public incident advisories, and published knowledge articles.',
    state: 'Active',
  },
  {
    area: 'Support Engineering',
    domain: 'Internal PSE Workbench & SLA Engine',
    scope:
      'Queue views, internal investigation notes, evidence timelines, business-calendar SLAs, escalations, and incident/problem coordination.',
    state: 'Active',
  },
  {
    area: 'Diagnostics & Governance',
    domain: 'Allowlisted Agent Execution, Knowledge & Runbooks',
    scope:
      'Cryptographically verified local diagnostic jobs, versioned knowledge reviews, audited runbook execution, notifications, and platform administration.',
    state: 'Active',
  },
];

export function FoundationOverviewPage() {
  const { user, activeOrganization } = useAuth();
  const primaryRoute = resolveDefaultRouteForUser(user);

  const primaryLabel = !user
    ? 'Sign in to NextTrace'
    : user.account_type === 'customer'
      ? 'Open Customer Portal'
      : primaryRoute === '/internal/admin'
        ? 'Open Admin Console'
        : 'Open PSE Workbench';

  return (
    <div className="space-y-6">
      <PageHeader
        title="NextTrace Support Operations Platform"
        description="Enterprise multi-tenant Product Support Engineering platform unifying customer ticket operations, SLA enforcement, incident & problem management, knowledge runbooks, and sandboxed diagnostics."
        actions={
          <>
            <ButtonLink to={primaryRoute} variant="primary" size="sm">
              {!user ? <Lock className="h-3.5 w-3.5" aria-hidden="true" /> : null}
              <span>{primaryLabel}</span>
              {user ? <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" /> : null}
            </ButtonLink>
            <ButtonLink to="/system-status" variant="secondary" size="sm">
              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
              Inspect System Status
            </ButtonLink>
          </>
        }
      />

      <Panel
        title="Platform Capabilities & Security Boundaries"
        description="Strict separation between tenant-scoped customer workflows and authorized internal support engineering operations."
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-zinc-200 text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
                <th className="py-2 pr-4 font-medium">Area</th>
                <th className="py-2 pr-4 font-medium">Capability</th>
                <th className="py-2 pr-4 font-medium">Operational Boundary</th>
                <th className="py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/80">
              {PLATFORM_CAPABILITIES.map((row) => (
                <tr key={row.area} className="align-top">
                  <td className="py-2.5 pr-4 font-medium text-zinc-900 dark:text-zinc-100">
                    {row.area}
                  </td>
                  <td className="py-2.5 pr-4 font-medium text-zinc-800 dark:text-zinc-200">
                    {row.domain}
                  </td>
                  <td className="py-2.5 pr-4 text-zinc-600 dark:text-zinc-400">{row.scope}</td>
                  <td className="py-2.5">
                    <Badge tone="success">{row.state}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="rounded-lg border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-zinc-200 bg-zinc-50 text-zinc-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-zinc-950 dark:text-zinc-50">
                {user ? `Signed in as ${user.display_name}` : 'Authentication required for operational workspaces'}
              </h2>
              <p className="mt-1 text-xs text-zinc-600 dark:text-zinc-400">
                {user
                  ? user.account_type === 'customer'
                    ? `Active organization scope: ${activeOrganization?.name ?? 'No active organization membership'}.`
                    : `Internal account scope (${user.global_roles.join(', ') || 'internal staff'}). Navigation reflects your active RBAC permissions.`
                  : 'Sign in with your customer portal or internal engineering credentials to open assigned tickets, knowledge resources, or administrative controls.'}
              </p>
            </div>
          </div>
          <ButtonLink to={primaryRoute} variant="secondary" size="sm">
            {primaryLabel}
          </ButtonLink>
        </div>
      </div>
    </div>
  );
}
