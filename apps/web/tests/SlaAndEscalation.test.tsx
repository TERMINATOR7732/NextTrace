import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const MGR_ID = '33333333-3333-3333-3333-333333333333';
const ESC_ID = '88888888-8888-8888-8888-888888888888';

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
      'platform.organizations.read',
      'support.tickets.read',
      'support.tickets.manage',
      'support.internal_notes.read',
      'support.sla.read',
      'support.sla.manage',
    ],
    support_organizations: [
      { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', expires_at: '2026-12-05T00:00:00Z' },
    ],
  };
}

describe('SLA & Escalation UI', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders SLA indicators, paused/breached state, and acknowledges escalation', async () => {
    let escStatus: 'open' | 'acknowledged' = 'open';

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? 'GET';

        if (url.endsWith('/api/v1/auth/me')) {
          return new Response(JSON.stringify(makeManager()), { status: 200 });
        }
        if (url.endsWith('/api/v1/auth/csrf')) {
          return new Response(
            JSON.stringify({ csrf_token: 'csrf-tok', header_name: 'X-CSRF-Token' }),
            { status: 200 },
          );
        }
        if (url.endsWith(`/api/v1/internal/tickets/${TICKET_ID}`) && method === 'GET') {
          return new Response(
            JSON.stringify({
              id: TICKET_ID,
              organization_id: ORG_ID,
              organization_name: 'Acme Corporation',
              organization_slug: 'acme-corp',
              reference: 'NT-8001',
              title: 'Latency spike',
              product_service: 'Core API',
              category: 'performance',
              impact: 'high',
              status: 'waiting_on_customer',
              priority: 'urgent',
              assigned_engineer_user_id: null,
              assigned_engineer_display_name: null,
              description: 'Slow',
              resolved_at: null,
              created_at: '2026-12-04T09:00:00Z',
              updated_at: '2026-12-04T09:00:00Z',
              messages: [],
            }),
            { status: 200 },
          );
        }
        if (url.includes('/timeline')) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.includes('/evidence')) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.endsWith('/api/v1/internal/assignees')) {
          return new Response(JSON.stringify([]), { status: 200 });
        }
        if (url.endsWith(`/api/v1/internal/tickets/${TICKET_ID}/sla`)) {
          return new Response(
            JSON.stringify({
              id: 'sla-1',
              organization_id: ORG_ID,
              ticket_id: TICKET_ID,
              sla_policy_id: 'pol-1',
              policy_name: 'Enterprise Urgent',
              policy_version: 2,
              first_response_deadline_at: '2026-12-04T09:30:00Z',
              resolution_deadline_at: '2026-12-04T11:00:00Z',
              first_response_met_at: null,
              resolution_met_at: null,
              first_response_breached_at: '2026-12-04T09:30:00Z',
              resolution_breached_at: null,
              first_response_status: 'breached',
              resolution_status: 'paused',
              first_response_remaining_seconds: -1800,
              resolution_remaining_seconds: 3600,
              is_paused: true,
              paused_at: '2026-12-04T09:45:00Z',
              accumulated_paused_seconds: 0,
              last_calculated_at: '2026-12-04T10:00:00Z',
            }),
            { status: 200 },
          );
        }
        if (url.endsWith(`/api/v1/internal/tickets/${TICKET_ID}/sla/events`)) {
          return new Response(
            JSON.stringify([
              {
                id: 'ev-1',
                ticket_id: TICKET_ID,
                event_type: 'response_breached',
                summary: 'First-response SLA deadline breached.',
                actor_user_id: null,
                actor_display_name: null,
                metadata: {},
                created_at: '2026-12-04T09:30:00Z',
              },
            ]),
            { status: 200 },
          );
        }
        if (url.includes('/api/v1/internal/escalations') && method === 'GET') {
          return new Response(
            JSON.stringify([
              {
                id: ESC_ID,
                organization_id: ORG_ID,
                ticket_id: TICKET_ID,
                ticket_sla_instance_id: 'sla-1',
                level_order: 1,
                sla_metric: 'first_response',
                target_type: 'support_manager',
                target_user_id: MGR_ID,
                target_display_name: 'Maya Manager',
                status: escStatus,
                triggered_at: '2026-12-04T09:30:00Z',
                acknowledged_at: null,
                acknowledged_by_user_id: null,
                acknowledged_by_display_name: null,
                resolved_at: null,
                resolved_by_user_id: null,
                notes: null,
              },
            ]),
            { status: 200 },
          );
        }
        if (url.endsWith(`/api/v1/internal/escalations/${ESC_ID}/acknowledge`) && method === 'POST') {
          escStatus = 'acknowledged';
          return new Response(
            JSON.stringify({
              id: ESC_ID,
              organization_id: ORG_ID,
              ticket_id: TICKET_ID,
              ticket_sla_instance_id: 'sla-1',
              level_order: 1,
              sla_metric: 'first_response',
              target_type: 'support_manager',
              target_user_id: MGR_ID,
              target_display_name: 'Maya Manager',
              status: 'acknowledged',
              triggered_at: '2026-12-04T09:30:00Z',
              acknowledged_at: '2026-12-04T10:01:00Z',
              acknowledged_by_user_id: MGR_ID,
              acknowledged_by_display_name: 'Maya Manager',
              resolved_at: null,
              resolved_by_user_id: null,
              notes: null,
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );

    const router = createMemoryRouter(appRoutes, {
      initialEntries: [`/internal/tickets/${TICKET_ID}`],
    });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText(/Enterprise Urgent \(v2\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Paused \(waiting on customer\)/i)).toBeInTheDocument();
    expect(screen.getByText('breached')).toBeInTheDocument();
    expect(screen.getByText(/Overdue by 30m/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Acknowledge/i }));
    await waitFor(() => {
      expect(screen.getByText('acknowledged')).toBeInTheDocument();
    });
  });
});
