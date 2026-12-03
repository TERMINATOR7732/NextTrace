import { Activity, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';

import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { Panel } from '@/components/Panel';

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
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-zinc-950">
            NextTrace Platform Foundation
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-zinc-600">
            Enterprise Product Support Engineering Operations Platform. Milestone M00 establishes
            repository boundaries, security conventions, database migration infrastructure, and the
            verified application shell.
          </p>
        </div>
        <Link
          to="/system-status"
          className="inline-flex items-center gap-2 rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-900 hover:bg-zinc-50"
        >
          <Activity className="h-3.5 w-3.5 text-zinc-600" aria-hidden="true" />
          Inspect System Status
        </Link>
      </div>

      <Panel
        title="Architectural Scope Boundaries"
        description="Explicit separation between active M00 foundation deliverables and deferred product capabilities."
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-zinc-200 text-zinc-500">
                <th className="py-2 pr-4 font-medium">Phase</th>
                <th className="py-2 pr-4 font-medium">Domain Scope</th>
                <th className="py-2 pr-4 font-medium">Architectural Boundary</th>
                <th className="py-2 font-medium">State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {MILESTONE_BOUNDARIES.map((row) => (
                <tr key={row.id} className="align-top">
                  <td className="py-2.5 pr-4 font-mono font-medium tabular-nums text-zinc-900">
                    {row.id}
                  </td>
                  <td className="py-2.5 pr-4 font-medium text-zinc-900">{row.domain}</td>
                  <td className="py-2.5 pr-4 text-zinc-600">{row.boundary}</td>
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
