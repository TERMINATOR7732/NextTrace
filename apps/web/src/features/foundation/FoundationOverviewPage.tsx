import { Activity, ShieldCheck } from 'lucide-react';

import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { Panel } from '@/components/Panel';
import { ButtonLink } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';

interface MilestoneRow {
  id: string;
  domain: string;
  boundary: string;
  status: 'Active' | 'Deferred';
}

const MILESTONE_BOUNDARIES: MilestoneRow[] = [
  {
    id: 'M00',
    domain: 'Foundation & Repository Architecture',
    boundary: 'Monorepo layout, FastAPI health/readiness, SQLAlchemy/Alembic baseline, React shell, CI',
    status: 'Active',
  },
  {
    id: 'M01',
    domain: 'Identity, Organizations & Tenant Isolation',
    boundary: 'Custom FastAPI auth, Argon2id, server sessions, RBAC, organization context',
    status: 'Deferred',
  },
  {
    id: 'M02',
    domain: 'Customer Portal & Ticket Operations',
    boundary: 'Tenant-scoped tickets, internal engineering notes, assignment workflows',
    status: 'Deferred',
  },
  {
    id: 'M03',
    domain: 'PSE Workbench & Diagnostic Agent',
    boundary: 'Windows Python agent, isolated container diagnostics, redacted evidence capture',
    status: 'Deferred',
  },
];

export function FoundationOverviewPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="NextTrace Platform Foundation"
        description="Enterprise Product Support Engineering Operations Platform. Milestone M00 establishes repository boundaries, security conventions, database migration infrastructure, and the verified application shell."
        actions={
          <ButtonLink to="/system-status" variant="secondary" size="sm">
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Inspect System Status
          </ButtonLink>
        }
      />

      <Panel
        title="Architectural Scope Boundaries"
        description="Explicit separation between active M00 foundation deliverables and deferred product capabilities."
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2 pr-4 font-medium">Phase</th>
                <th className="py-2 pr-4 font-medium">Domain Scope</th>
                <th className="py-2 pr-4 font-medium">Architectural Boundary</th>
                <th className="py-2 font-medium">State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {MILESTONE_BOUNDARIES.map((row) => (
                <tr key={row.id} className="align-top">
                  <td className="py-2.5 pr-4 font-mono font-medium tabular-nums text-slate-900 dark:text-slate-100">
                    {row.id}
                  </td>
                  <td className="py-2.5 pr-4 font-medium text-slate-900 dark:text-slate-100">
                    {row.domain}
                  </td>
                  <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-400">
                    {row.boundary}
                  </td>
                  <td className="py-2.5">
                    <Badge tone={row.status === 'Active' ? 'success' : 'neutral'}>
                      {row.status}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <EmptyState
        icon={ShieldCheck}
        title="Operational workflows are not enabled in M00"
        description="Authentication, customer organizations, ticket queues, and PSE diagnostic execution are intentionally omitted from this foundation milestone. Use System Status to verify live API and PostgreSQL readiness."
      />
    </div>
  );
}
