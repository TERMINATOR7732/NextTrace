import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const PSE_ID = '33333333-3333-3333-3333-333333333333';
const DEVICE_ID = '44444444-4444-4444-4444-444444444444';

function makeInternalUser() {
  return {
    id: PSE_ID,
    email: 'pse@nexttrace.test',
    display_name: 'Priya PSE',
    account_type: 'internal' as const,
    status: 'active' as const,
    organizations: [],
    global_roles: ['product_support_engineer'],
    permissions: [
      'support.tickets.read',
      'support.diagnostics.execute',
    ],
    support_organizations: [],
  };
}

describe('InternalAgentsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  it('lists enrolled agents, generates a one-time code without storing it in browser storage, and revokes a device', async () => {
    let devices = [
      {
        id: DEVICE_ID,
        owner_user_id: PSE_ID,
        owner_display_name: 'Priya PSE',
        device_name: 'PSE-WIN11-01',
        status: 'active',
        agent_version: '0.6.0',
        os_family: 'Windows',
        os_version: '11',
        capabilities: ['agent.health', 'agent.version', 'agent.platform_info'],
        health_status: 'healthy',
        last_seen_at: '2026-12-04T10:00:00Z' as string | null,
        is_stale: false,
        revoked_at: null as string | null,
        created_at: '2026-12-04T09:00:00Z',
        updated_at: '2026-12-04T10:00:00Z',
      },
    ];

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const method = init?.method ?? 'GET';

        if (url.endsWith('/api/v1/auth/me')) {
          return new Response(JSON.stringify(makeInternalUser()), { status: 200 });
        }
        if (url.endsWith('/api/v1/auth/csrf')) {
          return new Response(
            JSON.stringify({ csrf_token: 'csrf-tok', header_name: 'X-CSRF-Token' }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/internal/agents') && method === 'GET') {
          return new Response(JSON.stringify(devices), { status: 200 });
        }
        if (url.endsWith('/api/v1/internal/agents/enrollment-codes') && method === 'POST') {
          return new Response(
            JSON.stringify({
              code_id: '55555555-5555-5555-5555-555555555555',
              enrollment_code: 'NT-AG-OneTimeTestCode999',
              device_name_hint: 'PSE-LAPTOP',
              expires_at: '2026-12-04T10:30:00Z',
            }),
            { status: 201 },
          );
        }
        if (url.endsWith(`/api/v1/internal/agents/${DEVICE_ID}/revoke`) && method === 'POST') {
          devices = devices.map((d) =>
            d.id === DEVICE_ID
              ? { ...d, status: 'revoked', is_stale: true, revoked_at: '2026-12-04T10:05:00Z' }
              : d,
          );
          return new Response(
            JSON.stringify({
              device_id: DEVICE_ID,
              status: 'revoked',
              revoked_at: '2026-12-04T10:05:00Z',
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 });
      }),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal/agents'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('PSE-WIN11-01')).toBeInTheDocument();
    expect(screen.getByText('agent.health')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Device Name Hint/i), {
      target: { value: 'PSE-LAPTOP' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Generate Enrollment Code/i }));

    expect(await screen.findByTestId('issued-enrollment-code')).toHaveTextContent(
      'NT-AG-OneTimeTestCode999',
    );
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    fireEvent.click(screen.getByRole('button', { name: /^Revoke$/i }));
    fireEvent.click(screen.getByRole('button', { name: /Confirm Revoke/i }));

    await waitFor(() => {
      expect(screen.getByText('revoked')).toBeInTheDocument();
    });
  });
});
