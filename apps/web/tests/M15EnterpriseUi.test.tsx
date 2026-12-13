import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { formatDurationSeconds } from '@/features/internal/slaDisplay';
import { appRoutes } from '@/routes/router';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const ADMIN_USER = {
  id: 'admin-1',
  email: 'admin@nexttrace.io',
  display_name: 'Platform Admin',
  account_type: 'internal',
  status: 'active',
  global_roles: ['platform_admin', 'product_support_engineer'],
  permissions: [
    'platform.organizations.read',
    'platform.users.manage',
    'support.tickets.read',
  ],
  organizations: [],
};

const PLATFORM_ONLY_ADMIN_USER = {
  id: 'platform-admin-1',
  email: 'admin@nexttrace.local',
  display_name: 'NextTrace Platform Admin',
  account_type: 'internal',
  status: 'active',
  global_roles: ['platform_admin'],
  permissions: [
    'platform.organizations.read',
    'platform.organizations.manage',
    'platform.users.read',
    'platform.users.manage',
    'platform.support_grants.manage',
    'support.sla.read',
    'support.incidents.read',
    'support.problems.read',
    'support.knowledge.read',
    'support.runbooks.read',
  ],
  organizations: [],
  support_organizations: [],
};

const PSE_USER = {
  id: 'pse-1',
  email: 'pse@nexttrace.io',
  display_name: 'Regular PSE',
  account_type: 'internal',
  status: 'active',
  global_roles: ['product_support_engineer'],
  permissions: ['support.tickets.read'],
  organizations: [],
};

describe('M15 Enterprise UI & Platform Administration', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('formats SLA remaining duration safely without NaN or Infinity', () => {
    expect(formatDurationSeconds(null, 'met')).toBe('Completed');
    expect(formatDurationSeconds(undefined, 'active')).toBe('Remaining time unavailable');
    expect(formatDurationSeconds(Number.NaN, 'active')).toBe('Remaining time unavailable');
    expect(formatDurationSeconds(Number.POSITIVE_INFINITY, 'active')).toBe(
      'Remaining time unavailable',
    );
    expect(formatDurationSeconds(undefined, 'paused', true)).toBe('Paused');
    expect(formatDurationSeconds(undefined, 'breached')).toBe('Breached (overdue)');
    expect(formatDurationSeconds(5400, 'active')).toBe('1h 30m remaining');
    expect(formatDurationSeconds(-900, 'breached')).toBe('Overdue by 15m');
  });

  it('renders branded RouteErrorFallback when a child route throws without exposing stack traces', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ detail: 'unauth' }, 401));
    vi.spyOn(console, 'error').mockImplementation(() => {});

    function BoomRoute(): never {
      throw new Error('SENSITIVE_INTERNAL_SECRET_TRACE');
    }

    const root = appRoutes[0]!;
    const brokenRoutes = [
      {
        ...root,
        children: [
          {
            ...root.children![0]!,
            children: [
              ...(root.children![0]!.children ?? []),
              { path: 'boom', element: <BoomRoute /> },
            ],
          },
        ],
      },
    ];

    const router = createMemoryRouter(brokenRoutes, { initialEntries: ['/boom'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('Something went wrong')).toBeInTheDocument();
    expect(screen.queryByText(/SENSITIVE_INTERNAL_SECRET_TRACE/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Reload View/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Return to Home/i })).toBeInTheDocument();
    // Navigation remains usable inside AppShell
    expect(screen.getByRole('navigation', { name: /Primary Navigation/i })).toBeInTheDocument();
  });

  it('denies non-Platform-Admin users on /internal/admin', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) return jsonResponse(PSE_USER);
      if (url.endsWith('/notifications/unread-count')) return jsonResponse({ unread_count: 0 });
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal/admin'] });
    render(<RouterProvider router={router} />);

    expect(
      await screen.findByText(/Forbidden — Platform Administrator Role Required/i),
    ).toBeInTheDocument();
  });

  it('renders Platform Admin overview and Operations dashboard from backend APIs', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) return jsonResponse(ADMIN_USER);
      if (url.endsWith('/notifications/unread-count')) return jsonResponse({ unread_count: 0 });
      if (url.endsWith('/internal/admin/summary')) {
        return jsonResponse({
          organization_count: 4,
          user_count: 19,
          active_membership_count: 14,
          active_support_grant_count: 2,
          database_status: 'ok',
          storage_status: 'ok',
        });
      }
      if (url.endsWith('/internal/operations/health')) {
        return jsonResponse({
          service: 'NextTrace',
          environment: 'production',
          database: { status: 'ok' },
          storage: { provider: 'local', status: 'ok' },
          workers: [
            {
              worker_name: 'notification_worker',
              worker_instance_id: 'host-abc',
              worker_version: '0.1.0',
              status: 'running',
              heartbeat_age_seconds: 5,
              is_stale: false,
              poll_interval_seconds: 15,
              batch_size: 50,
              last_started_at: '2026-12-11T05:00:00Z',
              last_heartbeat_at: '2026-12-11T06:00:00Z',
              last_success_at: '2026-12-11T06:00:00Z',
              last_failure_at: null,
              consecutive_failures: 0,
              last_error_code: null,
              last_stats: { delivered: 3 },
            },
          ],
          notifications_queue: {
            pending_count: 1,
            processing_count: 0,
            delivered_count: 12,
            failed_count: 0,
            permanently_failed_count: 0,
            expired_lease_count: 0,
            recent_error_codes: [],
          },
          sla_scheduler: {
            active_instances: 6,
            breached_instances: 1,
            unacknowledged_escalations: 1,
          },
          config_posture: {
            app_env: 'production',
            csrf_secret_configured: true,
          },
        });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/internal/admin'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByRole('heading', { name: 'Platform Administration' })).toBeInTheDocument();
    expect(await screen.findByText('19')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('link', { name: /Operations Dashboard/i }));
    expect(await screen.findByText('notification_worker')).toBeInTheDocument();
    expect(screen.getByText('csrf_secret_configured')).toBeInTheDocument();
  });

  it('manages mobile drawer focus on open and restores focus on Escape', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ detail: 'unauth' }, 401));
    const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] });
    render(<RouterProvider router={router} />);

    const openBtn = await screen.findByRole('button', { name: /Open navigation menu/i });
    fireEvent.click(openBtn);

    const closeBtn = await screen.findByRole('button', { name: /Close navigation menu/i });
    await waitFor(() => {
      expect(document.activeElement).toBe(closeBtn);
    });

    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(document.activeElement).toBe(openBtn);
    });
  });

  it('redirects pure Platform Admin from /login to /internal/admin and gates /internal', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) return jsonResponse(PLATFORM_ONLY_ADMIN_USER);
      if (url.endsWith('/notifications/unread-count')) return jsonResponse({ unread_count: 0 });
      if (url.endsWith('/internal/admin/summary')) {
        return jsonResponse({
          organization_count: 2,
          user_count: 5,
          active_membership_count: 2,
          active_support_grant_count: 1,
          database_status: 'ok',
          storage_status: 'ok',
        });
      }
      return jsonResponse({}, 404);
    });

    const loginRouter = createMemoryRouter(appRoutes, { initialEntries: ['/login'] });
    render(<RouterProvider router={loginRouter} />);
    expect(await screen.findByRole('heading', { name: 'Platform Administration' })).toBeInTheDocument();

    const deniedRouter = createMemoryRouter(appRoutes, { initialEntries: ['/internal'] });
    render(<RouterProvider router={deniedRouter} />);
    expect(
      await screen.findByText('Forbidden — Internal Support Access Required'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: /Return to Assigned Workspace/i }),
    ).toHaveAttribute('href', '/internal/admin');
  });

  it('allows internal users to access /notifications instead of showing customer-only gate', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) return jsonResponse(PSE_USER);
      if (url.endsWith('/notifications/unread-count')) return jsonResponse({ unread_count: 0 });
      if (url.includes('/notifications?')) {
        return jsonResponse({
          items: [],
          unread_count: 0,
          total_count: 0,
        });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/notifications'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByRole('heading', { name: 'Notifications' })).toBeInTheDocument();
    expect(screen.queryByText('Customer Portal Access Required')).not.toBeInTheDocument();
  });

  it('opens AdminUsersPage user inspection panel and renders empty SLA support grant state', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) return jsonResponse(PLATFORM_ONLY_ADMIN_USER);
      if (url.endsWith('/notifications/unread-count')) return jsonResponse({ unread_count: 0 });
      if (url.includes('/internal/admin/users')) {
        return jsonResponse({
          items: [
            {
              id: 'user-inspect-1',
              email: 'cust@acme.local',
              display_name: 'Samira Customer',
              account_type: 'customer',
              status: 'active',
              global_roles: [],
              memberships: [
                {
                  organization_id: 'org-1',
                  organization_name: 'Acme Corporation',
                  organization_slug: 'acme-corp',
                  role_key: 'customer_user',
                  status: 'active',
                },
              ],
              created_at: '2026-12-10T00:00:00Z',
            },
          ],
          total: 1,
        });
      }
      return jsonResponse({}, 404);
    });

    const usersRouter = createMemoryRouter(appRoutes, {
      initialEntries: ['/internal/admin/users'],
    });
    render(<RouterProvider router={usersRouter} />);

    fireEvent.click(await screen.findByRole('button', { name: 'Inspect' }));
    expect(await screen.findByText(/user-inspect-1/i)).toBeInTheDocument();
    expect(screen.getByText(/Organization Memberships \(1\)/i)).toBeInTheDocument();

    const slaRouter = createMemoryRouter(appRoutes, { initialEntries: ['/internal/sla'] });
    render(<RouterProvider router={slaRouter} />);
    expect(
      await screen.findByText('No active organization support grants'),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: /Manage Support Grants/i }),
    ).toHaveAttribute('href', '/internal/admin/support-grants');
  });
});
