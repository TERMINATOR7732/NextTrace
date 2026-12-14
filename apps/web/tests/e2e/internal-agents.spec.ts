import { expect, test } from '@playwright/test';

const PSE_ID = '33333333-3333-3333-3333-333333333333';
const DEVICE_ID = '44444444-4444-4444-4444-444444444444';

test('internal engineer manages diagnostic agents and generates one-time enrollment code (mocked API)', async ({
  page,
}) => {
  let loggedIn = false;
  let devices = [
    {
      id: DEVICE_ID,
      owner_user_id: PSE_ID,
      owner_display_name: 'Priya PSE',
      device_name: 'PSE-WORKSTATION-01',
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
      device_name_hint: 'PENDING-E2E-BOX',
      status: 'pending',
      used_by_device_id: null,
      expires_at: '2026-12-04T11:00:00Z',
      used_at: null,
      revoked_at: null,
      created_at: '2026-12-04T09:50:00Z',
    },
  ];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === '/api/v1/auth/csrf') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ csrf_token: 'csrf-e2e-token', header_name: 'X-CSRF-Token' }),
      });
    }

    if (path === '/api/v1/auth/login' && method === 'POST') {
      loggedIn = true;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: PSE_ID,
          email: 'pse@nexttrace.test',
          display_name: 'Priya PSE',
          account_type: 'internal',
          status: 'active',
          organizations: [],
          global_roles: ['product_support_engineer'],
          permissions: ['support.tickets.read', 'support.diagnostics.execute'],
          support_organizations: [],
        }),
      });
    }

    if (path === '/api/v1/auth/me') {
      if (!loggedIn) {
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Not authenticated' }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: PSE_ID,
          email: 'pse@nexttrace.test',
          display_name: 'Priya PSE',
          account_type: 'internal',
          status: 'active',
          organizations: [],
          global_roles: ['product_support_engineer'],
          permissions: ['support.tickets.read', 'support.diagnostics.execute'],
          support_organizations: [],
        }),
      });
    }

    if (path === '/api/v1/internal/workbench/summary') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          counts: {
            my_queue: 0,
            team_queue: 0,
            unassigned: 0,
            waiting_on_customer: 0,
            urgent_open: 0,
          },
          recent_tickets: [],
        }),
      });
    }

    if (path === '/api/v1/internal/agents' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(devices),
      });
    }

    if (path === '/api/v1/internal/agents/enrollment-codes' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(codes),
      });
    }

    if (path === '/api/v1/internal/agents/installer/metadata' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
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
      });
    }

    if (path === '/api/v1/internal/agents/enrollment-codes' && method === 'POST') {
      codes = [
        {
          id: '55555555-5555-5555-5555-555555555555',
          created_by_user_id: PSE_ID,
          created_by_display_name: 'Priya PSE',
          device_name_hint: 'PSE-E2E-BOX',
          status: 'pending',
          used_by_device_id: null,
          expires_at: '2026-12-04T10:30:00Z',
          used_at: null,
          revoked_at: null,
          created_at: '2026-12-04T10:01:00Z',
        },
        ...codes,
      ];
      return route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify({
          code_id: '55555555-5555-5555-5555-555555555555',
          enrollment_code: 'NT-AG-PlaywrightOnce123',
          device_name_hint: 'PSE-E2E-BOX',
          expires_at: '2026-12-04T10:30:00Z',
        }),
      });
    }

    if (path === `/api/v1/internal/agents/${DEVICE_ID}/revoke` && method === 'POST') {
      devices = devices.map((d) =>
        d.id === DEVICE_ID
          ? { ...d, status: 'revoked', is_stale: true, revoked_at: '2026-12-04T10:05:00Z' }
          : d,
      );
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          device_id: DEVICE_ID,
          status: 'revoked',
          revoked_at: '2026-12-04T10:05:00Z',
        }),
      });
    }

    return route.fulfill({
      status: 404,
      contentType: 'application/json',
      body: JSON.stringify({ detail: `Unhandled mock path ${path}` }),
    });
  });

  await page.goto('/login');
  await page.getByLabel(/Email/i).fill('pse@nexttrace.test');
  await page.getByLabel(/Password/i).fill('StrongPassword!123');
  await page.getByRole('button', { name: /Sign In/i }).click();

  await page.getByRole('link', { name: /Diagnostic Agents/i }).click();
  await expect(page.getByText('PSE-WORKSTATION-01')).toBeVisible();
  await expect(page.getByText('NextTraceAgent-Setup-0.7.0.exe')).toBeVisible();
  await expect(page.getByText('Online', { exact: true })).toBeVisible();
  await expect(page.getByText('Pending enrollment', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: /Details/i }).click();
  await expect(page.getByText(/Device Details: PSE-WORKSTATION-01/i)).toBeVisible();

  await page.getByLabel(/Device Name Hint/i).fill('PSE-E2E-BOX');
  await page.getByRole('button', { name: /Generate Enrollment Code/i }).click();
  await expect(page.getByTestId('issued-enrollment-code')).toContainText('NT-AG-PlaywrightOnce123');
  await expect(page.getByRole('button', { name: /Copy Code/i })).toBeVisible();
  await expect(page.getByRole('button', { name: /Copy Command/i })).toBeVisible();

  await page.getByRole('button', { name: /^Revoke$/i }).click();
  await page.getByRole('button', { name: /Confirm Revoke/i }).click();
  await expect(page.getByText('Revoked', { exact: true })).toBeVisible();
});
