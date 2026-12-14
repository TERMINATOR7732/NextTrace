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
        agent_version: '0.7.0',
        os_family: 'Windows',
        os_version: '11',
        capabilities: ['agent.health', 'agent.version', 'agent.platform_info'],
        health_status: 'healthy',
        last_seen_at: '2026-12-04T10:00:00Z' as string | null,
        is_stale: false,
        credential_rotated_at: '2026-12-04T09:30:00Z' as string | null,
        revoked_at: null as string | null,
        created_at: '2026-12-04T09:00:00Z',
        updated_at: '2026-12-04T10:00:00Z',
      },
      {
        id: '66666666-6666-4666-8666-666666666666',
        owner_user_id: PSE_ID,
        owner_display_name: 'Priya PSE',
        device_name: 'PSE-WIN11-02',
        status: 'active',
        agent_version: '0.7.0',
        os_family: 'Windows',
        os_version: '11',
        capabilities: ['agent.health'],
        health_status: 'healthy',
        last_seen_at: null as string | null,
        is_stale: true,
        credential_rotated_at: null as string | null,
        revoked_at: null as string | null,
        created_at: '2026-12-04T09:50:00Z',
        updated_at: '2026-12-04T09:50:00Z',
      },
    ];
    let codes: Array<{
      id: string;
      created_by_user_id: string;
      created_by_display_name: string;
      device_name_hint: string | null;
      status: 'pending' | 'used' | 'expired' | 'revoked';
      used_by_device_id: string | null;
      expires_at: string;
      used_at: string | null;
      revoked_at: string | null;
      created_at: string;
    }> = [
      {
        id: '55555555-5555-5555-5555-555555555550',
        created_by_user_id: PSE_ID,
        created_by_display_name: 'Priya PSE',
        device_name_hint: 'INITIAL-BOX',
        status: 'pending',
        used_by_device_id: null,
        expires_at: '2026-12-04T11:00:00Z',
        used_at: null,
        revoked_at: null,
        created_at: '2026-12-04T09:45:00Z',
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
        if (url.endsWith('/api/v1/internal/agents/enrollment-codes') && method === 'GET') {
          return new Response(JSON.stringify(codes), { status: 200 });
        }
        if (url.endsWith('/api/v1/internal/agents/installer/metadata') && method === 'GET') {
          return new Response(
            JSON.stringify({
              available: true,
              filename: 'NextTraceAgent-Setup-0.7.0.exe',
              version: '0.7.0',
              sha256: 'd7761362ca3e352bb39691fabb4121d2c7a1d3f3f93fa55b182d4f29a10c8544',
              size_bytes: 10485760,
              platform: 'windows-x64',
              signed: false,
              min_os: 'Windows 10 / 11 (x64, per-user non-admin)',
              reason: null,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/internal/agents/enrollment-codes') && method === 'POST') {
          codes = [
            {
              id: '55555555-5555-5555-5555-555555555555',
              created_by_user_id: PSE_ID,
              created_by_display_name: 'Priya PSE',
              device_name_hint: 'PSE-LAPTOP',
              status: 'pending',
              used_by_device_id: null,
              expires_at: '2026-12-04T10:30:00Z',
              used_at: null,
              revoked_at: null,
              created_at: '2026-12-04T10:01:00Z',
            },
            ...codes,
          ];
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
        if (
          url.endsWith('/api/v1/internal/agents/enrollment-codes/55555555-5555-5555-5555-555555555550/revoke') &&
          method === 'POST'
        ) {
          codes = codes.map((c) =>
            c.id === '55555555-5555-5555-5555-555555555550'
              ? { ...c, status: 'revoked' as const, revoked_at: '2026-12-04T10:02:00Z' }
              : c,
          );
          return new Response(
            JSON.stringify({
              code_id: '55555555-5555-5555-5555-555555555550',
              status: 'revoked',
              revoked_at: '2026-12-04T10:02:00Z',
            }),
            { status: 200 },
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
    expect(screen.getByText('NextTraceAgent-Setup-0.7.0.exe')).toBeInTheDocument();
    expect(screen.getByText('Online')).toBeInTheDocument();
    expect(screen.getByText('Enrolled')).toBeInTheDocument();
    expect(screen.getByText('Pending enrollment')).toBeInTheDocument();
    expect(screen.getByText('agent.version')).toBeInTheDocument();

    const [detailsButton] = screen.getAllByRole('button', { name: /Details/i });
    if (!detailsButton) throw new Error('Expected Details button');
    fireEvent.click(detailsButton);
    expect(await screen.findByText(/Device Details: PSE-WIN11-01/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Device Name Hint/i), {
      target: { value: 'PSE-LAPTOP' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Generate Enrollment Code/i }));

    expect(await screen.findByTestId('issued-enrollment-code')).toHaveTextContent(
      'NT-AG-OneTimeTestCode999',
    );
    expect(screen.getByRole('button', { name: /Copy Code/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Copy Command/i })).toBeInTheDocument();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    const revokeCodeButtons = screen.getAllByRole('button', { name: /^Revoke Code$/i });
    const targetRevokeCodeBtn = revokeCodeButtons[1];
    if (!targetRevokeCodeBtn) throw new Error('Expected Revoke Code button');
    fireEvent.click(targetRevokeCodeBtn);
    fireEvent.click(screen.getByRole('button', { name: /Confirm Code Revoke/i }));

    const [revokeDeviceBtn] = screen.getAllByRole('button', { name: /^Revoke$/i });
    if (!revokeDeviceBtn) throw new Error('Expected device Revoke button');
    fireEvent.click(revokeDeviceBtn);
    fireEvent.click(screen.getByRole('button', { name: /Confirm Revoke/i }));

    await waitFor(() => {
      expect(screen.getAllByText('Revoked').length).toBeGreaterThanOrEqual(2);
    });
  });
});
