import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';
const DEVICE_ID = '44444444-4444-4444-4444-444444444444';
const JOB_ID = '66666666-6666-6666-6666-666666666666';

function makePseUser() {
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
      'support.diagnostics.execute',
    ],
    support_organizations: [
      { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', expires_at: '2026-12-05T00:00:00Z' },
    ],
  };
}

describe('TicketDiagnosticsSection', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('requires explicit confirmation before launching a diagnostic and displays job status', async () => {
    const jobs: Array<Record<string, unknown>> = [];

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? 'GET';

        if (url.endsWith('/api/v1/auth/me')) {
          return new Response(JSON.stringify(makePseUser()), { status: 200 });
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
              reference: 'NT-7001',
              title: 'Gateway 502',
              product_service: 'Gateway',
              category: 'integration',
              impact: 'high',
              status: 'open',
              priority: 'high',
              assigned_engineer_user_id: PSE_ID,
              assigned_engineer_display_name: 'Priya PSE',
              description: '502 errors',
              resolved_at: null,
              created_at: '2026-12-04T09:00:00Z',
              updated_at: '2026-12-04T09:00:00Z',
              messages: [],
            }),
            { status: 200 },
          );
        }
        if (url.includes(`/api/v1/internal/tickets/${TICKET_ID}/timeline`)) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.includes(`/api/v1/internal/tickets/${TICKET_ID}/evidence`)) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.endsWith('/api/v1/internal/assignees')) {
          return new Response(JSON.stringify([]), { status: 200 });
        }
        if (url.endsWith('/api/v1/internal/diagnostics/capabilities')) {
          return new Response(
            JSON.stringify([
              {
                capability_id: 'diagnostic.http_health_check',
                version: '1.0.0',
                name: 'HTTPS Endpoint Health Check',
                description: 'Checks one approved HTTPS endpoint.',
                risk_classification: 'low',
                required_permission: 'support.diagnostics.execute',
                timeout_seconds: 10,
                output_limit_bytes: 32768,
                requires_sandbox: true,
                requires_network: true,
              },
            ]),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/internal/agents')) {
          return new Response(
            JSON.stringify([
              {
                id: DEVICE_ID,
                owner_user_id: PSE_ID,
                owner_display_name: 'Priya PSE',
                device_name: 'PSE-BOX-01',
                status: 'active',
                agent_version: '0.6.0',
                os_family: 'Windows',
                os_version: '11',
                capabilities: ['agent.health', 'diagnostic.http_health_check'],
                health_status: 'healthy',
                last_seen_at: '2026-12-04T10:00:00Z',
                is_stale: false,
                revoked_at: null,
                created_at: '2026-12-04T09:00:00Z',
                updated_at: '2026-12-04T10:00:00Z',
              },
            ]),
            { status: 200 },
          );
        }
        if (url.endsWith(`/api/v1/internal/tickets/${TICKET_ID}/diagnostic-jobs`) && method === 'GET') {
          return new Response(JSON.stringify(jobs), { status: 200 });
        }
        if (url.endsWith(`/api/v1/internal/tickets/${TICKET_ID}/diagnostic-jobs`) && method === 'POST') {
          const created = {
            id: JOB_ID,
            organization_id: ORG_ID,
            ticket_id: TICKET_ID,
            device_id: DEVICE_ID,
            device_name: 'PSE-BOX-01',
            issued_by_user_id: PSE_ID,
            issued_by_display_name: 'Priya PSE',
            capability_id: 'diagnostic.http_health_check',
            capability_version: '1.0.0',
            status: 'succeeded',
            correlation_id: 'corr-1',
            parameters: { url: 'https://status.example.com/health', method: 'HEAD' },
            result: { status_code: 200, tls_verified: true },
            error_code: null,
            error_message: null,
            evidence_id: '77777777-7777-7777-7777-777777777777',
            sandbox_provider: 'docker',
            image_digest: 'sha256:' + 'a'.repeat(64),
            duration_ms: 85,
            claimed_at: '2026-12-04T10:00:01Z',
            started_at: '2026-12-04T10:00:01Z',
            completed_at: '2026-12-04T10:00:02Z',
            cancelled_at: null,
            expires_at: '2026-12-04T10:05:00Z',
            created_at: '2026-12-04T10:00:00Z',
          };
          jobs.unshift(created);
          return new Response(JSON.stringify(created), { status: 201 });
        }
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );

    const router = createMemoryRouter(appRoutes, {
      initialEntries: [`/internal/tickets/${TICKET_ID}`],
    });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('Sandboxed Diagnostics')).toBeInTheDocument();
    expect(await screen.findByText(/Risk: low/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/HTTPS Target URL/i), {
      target: { value: 'https://status.example.com/health' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Review & Launch Diagnostic/i }));

    const confirmBox = await screen.findByTestId('diagnostic-confirmation-box');
    expect(confirmBox).toHaveTextContent('HEAD https://status.example.com/health');
    expect(confirmBox).toHaveTextContent('PSE-BOX-01');

    fireEvent.click(screen.getByRole('button', { name: /Confirm & Run Diagnostic/i }));

    await waitFor(() => {
      expect(screen.getByText('succeeded')).toBeInTheDocument();
      expect(screen.getByText(/Stored as internal evidence/i)).toBeInTheDocument();
    });
  });
});
