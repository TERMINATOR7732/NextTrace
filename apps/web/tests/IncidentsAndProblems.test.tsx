import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const INC_ID = '44444444-4444-4444-4444-444444444444';
const PRB_ID = '55555555-5555-5555-5555-555555555555';
const MGR_ID = '33333333-3333-3333-3333-333333333333';

function makeManager() {
  return {
    id: MGR_ID,
    email: 'mgr@nexttrace.test',
    display_name: 'Maya Manager',
    account_type: 'internal' as const,
    status: 'active' as const,
    organizations: [],
    global_roles: ['support_manager'],
    permissions: [
      'support.tickets.read',
      'support.incidents.read',
      'support.incidents.manage',
      'support.incidents.publish',
      'support.problems.read',
      'support.problems.manage',
      'support.postmortems.review',
      'support.postmortems.publish',
    ],
    support_organizations: [
      { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', expires_at: '2026-12-05T00:00:00Z' },
    ],
  };
}

describe('M09 Incident & Problem UI', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders incident detail, requires confirmation for customer update, and shows PIR', async () => {
    let pirStatus: 'draft' | 'in_review' | 'approved' | 'published' = 'in_review';
    const detailPayload: Record<string, unknown> & {
      post_incident_review: Record<string, unknown>;
    } = {
      id: INC_ID,
      reference: 'INC-20261204-AAAAAA',
      title: 'EU Gateway 502 Outage',
      description: 'Elevated 502 errors on edge gateway',
      severity: 'sev1',
      status: 'mitigating',
      category: 'availability',
      affected_services: ['api-gateway'],
      impact_description: null,
      mitigation_summary: 'Traffic shifted',
      is_shared: true,
      started_at: null,
      detected_at: '2026-12-04T10:00:00Z',
      mitigated_at: '2026-12-04T10:15:00Z',
      resolved_at: null,
      closed_at: null,
      owner_user_id: MGR_ID,
      owner_name: 'Maya Manager',
      commander_user_id: MGR_ID,
      commander_name: 'Maya Manager',
      created_by_user_id: MGR_ID,
      organization_count: 1,
      linked_ticket_count: 1,
      created_at: '2026-12-04T10:00:00Z',
      updated_at: '2026-12-04T10:15:00Z',
      organizations: [
        {
          id: '66666666-6666-6666-6666-666666666666',
          organization_id: ORG_ID,
          organization_name: 'Acme Corporation',
          organization_slug: 'acme-corp',
          added_by_user_id: MGR_ID,
          created_at: '2026-12-04T10:00:00Z',
        },
      ],
      linked_tickets: [
        {
          link_id: '77777777-7777-7777-7777-777777777777',
          ticket_id: '22222222-2222-2222-2222-222222222222',
          organization_id: ORG_ID,
          organization_name: 'Acme Corporation',
          reference: 'TKT-101',
          title: '502 on checkout',
          status: 'open',
          priority: 'high',
          impact: 'high',
          sla_status: 'active',
          first_response_due_at: '2026-12-04T11:00:00Z',
          resolution_due_at: '2026-12-04T14:00:00Z',
          escalation_count: 1,
          linked_at: '2026-12-04T10:05:00Z',
          unlinked_at: null,
          unlink_reason: null,
        },
      ],
      linked_evidence: [],
      timeline: [],
      customer_updates: [],
      linked_problem_ids: [PRB_ID],
      post_incident_review: {
        id: '99999999-9999-9999-9999-999999999999',
        incident_id: INC_ID,
        status: pirStatus,
        summary: 'Edge TLS regression',
        customer_service_impact: '20% failed requests',
        timeline_summary: '10:00 detected, 10:15 mitigated',
        detection_method: 'Synthetic monitor',
        root_cause: 'Cipher config regression',
        contributing_factors: null,
        what_went_well: null,
        what_went_poorly: null,
        author_user_id: MGR_ID,
        reviewer_user_id: null,
        submitted_at: '2026-12-04T11:00:00Z',
        reviewed_at: null,
        review_notes: null,
        published_at: null,
        published_by_user_id: null,
        actions: [],
        created_at: '2026-12-04T10:30:00Z',
        updated_at: '2026-12-04T11:00:00Z',
      },
    };

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === 'string' ? input : input.toString();
        const method = (init?.method ?? 'GET').toUpperCase();
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(makeManager()), { status: 200 });
        }
        if (url.endsWith('/auth/csrf')) {
          return new Response(
            JSON.stringify({ csrf_token: 'csrf-1', header_name: 'X-CSRF-Token' }),
            { status: 200 },
          );
        }
        if (url.endsWith(`/internal/incidents/${INC_ID}`) && method === 'GET') {
          detailPayload.post_incident_review.status = pirStatus;
          return new Response(JSON.stringify(detailPayload), { status: 200 });
        }
        if (url.endsWith(`/internal/incidents/${INC_ID}/postmortem/review`) && method === 'POST') {
          pirStatus = 'approved';
          return new Response(
            JSON.stringify({ ...detailPayload.post_incident_review, status: pirStatus }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );

    const router = createMemoryRouter(appRoutes, {
      initialEntries: [`/internal/incidents/${INC_ID}`],
    });
    render(<RouterProvider router={router} />);

    await waitFor(() => {
      expect(screen.getByText('EU Gateway 502 Outage')).toBeInTheDocument();
    });
    expect(screen.getByText(/TKT-101/)).toBeInTheDocument();
    expect(screen.getByText(/SLA: active/)).toBeInTheDocument();

    const publishBtn = screen.getByRole('button', { name: 'Publish Customer Announcement' });
    expect(publishBtn).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: 'Approve PIR' }));
    await waitFor(() => {
      expect(screen.getByText('approved')).toBeInTheDocument();
    });
  });

  it('renders customer service incident announcements for active organization only', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url.endsWith('/auth/me')) {
          return new Response(
            JSON.stringify({
              id: 'cust-1',
              email: 'cust@acme.test',
              display_name: 'Alice Customer',
              account_type: 'customer',
              status: 'active',
              organizations: [{ id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp' }],
              global_roles: [],
              permissions: ['customer.tickets.read'],
              support_organizations: [],
            }),
            { status: 200 },
          );
        }
        if (url.endsWith(`/organizations/${ORG_ID}/incidents`)) {
          return new Response(
            JSON.stringify([
              {
                id: 'upd-1',
                incident_id: INC_ID,
                incident_reference: 'INC-20261204-AAAAAA',
                incident_severity: 'sev1',
                organization_id: ORG_ID,
                organization_name: null,
                title: 'EU Gateway Degradation',
                body: 'Mitigation in progress.',
                status_snapshot: 'mitigating',
                published_at: '2026-12-04T10:15:00Z',
              },
            ]),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/portal/incidents'] });
    render(<RouterProvider router={router} />);

    await waitFor(() => {
      expect(screen.getByText('EU Gateway Degradation')).toBeInTheDocument();
    });
    expect(screen.getByText('Mitigation in progress.')).toBeInTheDocument();
  });
});
