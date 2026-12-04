import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';

function makeInternalPse() {
  return {
    id: PSE_ID,
    email: 'pse@nexttrace.test',
    display_name: 'Priya PSE',
    account_type: 'internal' as const,
    status: 'active' as const,
    organizations: [],
    global_roles: ['product_support_engineer'],
    permissions: [
      'platform.organizations.read',
      'support.tickets.read',
      'support.tickets.manage',
      'support.internal_notes.read',
    ],
    support_organizations: [
      {
        id: ORG_ID,
        name: 'Acme Corporation',
        slug: 'acme-corp',
        expires_at: '2026-12-04T12:00:00Z',
      },
    ],
  };
}

function makeTicketDetail(overrides: Record<string, unknown> = {}) {
  return {
    id: TICKET_ID,
    organization_id: ORG_ID,
    organization_name: 'Acme Corporation',
    organization_slug: 'acme-corp',
    reference: 'NT-INT00001',
    title: 'Telemetry ingestion lag',
    product_service: 'Telemetry Ingest',
    category: 'performance',
    impact: 'high',
    status: 'new',
    priority: 'normal',
    assigned_engineer_user_id: null,
    assigned_engineer_display_name: null,
    description: 'Ingestion delayed by 10 minutes.',
    resolved_at: null,
    created_at: '2026-12-03T12:00:00Z',
    updated_at: '2026-12-03T12:00:00Z',
    messages: [],
    activity: [
      {
        id: 'act-1',
        ticket_id: TICKET_ID,
        actor_user_id: 'cust-1',
        actor_display_name: 'Alex Customer',
        event_type: 'ticket_created',
        visibility: 'customer_visible',
        summary: 'Ticket submitted via customer portal.',
        previous_value: null,
        new_value: 'new',
        created_at: '2026-12-03T12:00:00Z',
      },
    ],
    ...overrides,
  };
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('NextTrace M03 Internal Support Workbench', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('forbids customer accounts from accessing /internal/tickets', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse({
        id: 'cust-1',
        email: 'alex@acme.test',
        display_name: 'Alex Customer',
        account_type: 'customer',
        status: 'active',
        organizations: [
          {
            id: ORG_ID,
            name: 'Acme Corporation',
            slug: 'acme-corp',
            role_key: 'customer_user',
          },
        ],
        global_roles: [],
        permissions: [],
        support_organizations: [],
      }),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal/tickets'] });
    render(<RouterProvider router={router} />);

    expect(
      await screen.findByText('Forbidden — Internal Support Access Required'),
    ).toBeInTheDocument();
  });

  it('renders internal queue, opens workspace, and updates assignment/status/priority/messages', async () => {
    let currentDetail = makeTicketDetail();

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = init?.method ?? 'GET';

      if (url.endsWith('/auth/me')) {
        return jsonResponse(makeInternalPse());
      }
      if (url.endsWith('/auth/csrf')) {
        return jsonResponse({ csrf_token: 'csrf-internal', header_name: 'X-CSRF-Token' });
      }
      if (url.endsWith('/internal/assignees')) {
        return jsonResponse([
          { id: PSE_ID, display_name: 'Priya PSE', role_keys: ['product_support_engineer'] },
        ]);
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/assignment`) && method === 'PATCH') {
        currentDetail = makeTicketDetail({
          ...currentDetail,
          assigned_engineer_user_id: PSE_ID,
          assigned_engineer_display_name: 'Priya PSE',
        });
        return jsonResponse(currentDetail);
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/status`) && method === 'PATCH') {
        currentDetail = makeTicketDetail({ ...currentDetail, status: 'open' });
        return jsonResponse(currentDetail);
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/priority`) && method === 'PATCH') {
        currentDetail = makeTicketDetail({ ...currentDetail, priority: 'urgent' });
        return jsonResponse(currentDetail);
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/messages`) && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          visibility: string;
          body: string;
        };
        const msg = {
          id: `msg-${Date.now()}`,
          ticket_id: TICKET_ID,
          author_user_id: PSE_ID,
          author_display_name: 'Priya PSE',
          visibility: body.visibility,
          body: body.body,
          created_at: '2026-12-03T12:05:00Z',
        };
        currentDetail = makeTicketDetail({
          ...currentDetail,
          messages: [...(currentDetail.messages as unknown[]), msg],
        });
        return jsonResponse(msg, 201);
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/evidence`) && method === 'POST') {
        return jsonResponse(
          {
            id: 'ev-1',
            organization_id: ORG_ID,
            ticket_id: TICKET_ID,
            category: 'observation',
            classification: 'relevant',
            visibility: 'internal_only',
            title: 'Upstream 502 trace',
            description: 'Confirmed gateway timeout',
            content: 'HTTP 502 from upstream',
            source_reference: null,
            metadata: null,
            created_by_user_id: PSE_ID,
            created_by_display_name: 'Priya PSE',
            updated_by_user_id: null,
            updated_by_display_name: null,
            created_at: '2026-12-04T09:00:00Z',
            updated_at: '2026-12-04T09:00:00Z',
          },
          201,
        );
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/evidence`) && method === 'GET') {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}/timeline`) && method === 'GET') {
        return jsonResponse({ items: currentDetail.activity, total: 1, limit: 50, offset: 0 });
      }
      if (url.includes(`/internal/tickets/${TICKET_ID}`) && method === 'GET') {
        return jsonResponse(currentDetail);
      }
      if (url.includes('/internal/tickets') && method === 'GET') {
        return jsonResponse({ items: [currentDetail], total: 1, limit: 15, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal/tickets'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('PSE Workbench')).toBeInTheDocument();
    expect(await screen.findByText('NT-INT00001')).toBeInTheDocument();

    // Switch to My Queue tab
    fireEvent.click(screen.getByRole('tab', { name: 'My Queue' }));
    expect(await screen.findByText('NT-INT00001')).toBeInTheDocument();

    // Reset Filters button works cleanly
    fireEvent.click(screen.getByRole('button', { name: 'Reset Filters' }));

    fireEvent.click(screen.getByRole('link', { name: 'Telemetry ingestion lag' }));
    expect(await screen.findByText('Workflow Controls')).toBeInTheDocument();

    // Assign PSE
    fireEvent.change(await screen.findByLabelText('Assigned Engineer'), {
      target: { value: PSE_ID },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => {
      expect(screen.getByText('Priya PSE', { selector: 'dd span' })).toBeInTheDocument();
    });

    // Transition status
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await waitFor(() => {
      expect(screen.getAllByText('Open').length).toBeGreaterThan(0);
    });

    // Update priority
    fireEvent.change(screen.getByLabelText('Triage Priority'), {
      target: { value: 'urgent' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Update' }));
    expect(await screen.findByText('Priority: Urgent')).toBeInTheDocument();

    // Post internal note
    fireEvent.change(screen.getByLabelText('Message body'), {
      target: { value: 'Checked worker pool metrics.' },
    });
    expect(screen.getByRole('note')).toHaveTextContent('Internal Note Mode');
    fireEvent.click(screen.getByRole('button', { name: 'Post Internal Note' }));
    expect(await screen.findByText('Checked worker pool metrics.')).toBeInTheDocument();
    expect(screen.getByText('Internal Note')).toBeInTheDocument();

    // Investigation Evidence section renders empty state and allows adding evidence
    expect(
      await screen.findByText('No investigation evidence recorded yet for this ticket.'),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Add Evidence' }));
    fireEvent.change(screen.getByLabelText('Evidence Title'), {
      target: { value: 'Upstream 502 trace' },
    });
    fireEvent.change(screen.getByLabelText('Summary / Finding Description'), {
      target: { value: 'Confirmed gateway timeout' },
    });
    fireEvent.change(screen.getByLabelText('Safe Text Evidence'), {
      target: { value: 'HTTP 502 from upstream' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save Evidence' }));
    await waitFor(() => {
      expect(screen.queryByLabelText('Evidence Title')).not.toBeInTheDocument();
    });
  });

  it('renders PSE Workbench landing page with server-computed counts and previews', async () => {
    const ticket = makeTicketDetail();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) {
        return jsonResponse(makeInternalPse());
      }
      if (url.endsWith('/internal/workbench/summary')) {
        return jsonResponse({
          my_queue_count: 2,
          team_queue_count: 7,
          unassigned_count: 3,
          waiting_on_customer_count: 1,
          recently_updated_24h_count: 5,
        });
      }
      if (url.includes('/internal/tickets')) {
        return jsonResponse({ items: [ticket], total: 1, limit: 5, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('Welcome, Priya PSE')).toBeInTheDocument();
    expect(screen.getByText('My Assigned Queue')).toBeInTheDocument();
    expect(screen.getByText('Unassigned Triage')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
  });
});
