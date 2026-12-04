import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';
const DEVICE_ID = '44444444-4444-4444-4444-444444444444';
const JOB_ID = '66666666-6666-6666-6666-666666666666';

test('PSE launches sandboxed diagnostic from ticket workspace with confirmation (mocked API)', async ({
  page,
}) => {
  let loggedIn = false;
  const jobs: Array<Record<string, unknown>> = [];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === '/api/v1/auth/csrf') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ csrf_token: 'csrf-e2e', header_name: 'X-CSRF-Token' }),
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
          permissions: [
            'platform.organizations.read',
            'support.tickets.read',
            'support.tickets.manage',
            'support.internal_notes.read',
            'support.diagnostics.execute',
          ],
          support_organizations: [
            {
              id: ORG_ID,
              name: 'Acme Corporation',
              slug: 'acme-corp',
              expires_at: '2026-12-05T00:00:00Z',
            },
          ],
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
          permissions: [
            'platform.organizations.read',
            'support.tickets.read',
            'support.tickets.manage',
            'support.internal_notes.read',
            'support.diagnostics.execute',
          ],
          support_organizations: [
            {
              id: ORG_ID,
              name: 'Acme Corporation',
              slug: 'acme-corp',
              expires_at: '2026-12-05T00:00:00Z',
            },
          ],
        }),
      });
    }

    if (path === '/api/v1/internal/workbench/summary') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          my_queue_count: 1,
          team_queue_count: 1,
          unassigned_count: 0,
          waiting_on_customer_count: 0,
          recently_updated_24h_count: 1,
        }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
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
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/timeline`) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], total: 0 }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/evidence`) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], total: 0 }),
      });
    }

    if (path === '/api/v1/internal/assignees') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
    }

    if (path === '/api/v1/internal/diagnostics/capabilities') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            capability_id: 'diagnostic.log_pattern_analysis',
            version: '1.0.0',
            name: 'Log Pattern Analysis',
            description: 'Analyzes a supplied log excerpt offline.',
            risk_classification: 'low',
            required_permission: 'support.diagnostics.execute',
            timeout_seconds: 5,
            output_limit_bytes: 32768,
            requires_sandbox: true,
            requires_network: false,
          },
        ]),
      });
    }

    if (path === '/api/v1/internal/agents') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            id: DEVICE_ID,
            owner_user_id: PSE_ID,
            owner_display_name: 'Priya PSE',
            device_name: 'PSE-BOX-E2E',
            status: 'active',
            agent_version: '0.6.0',
            os_family: 'Windows',
            os_version: '11',
            capabilities: ['agent.health', 'diagnostic.log_pattern_analysis'],
            health_status: 'healthy',
            last_seen_at: '2026-12-04T10:00:00Z',
            is_stale: false,
            revoked_at: null,
            created_at: '2026-12-04T09:00:00Z',
            updated_at: '2026-12-04T10:00:00Z',
          },
        ]),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/diagnostic-jobs` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(jobs),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/diagnostic-jobs` && method === 'POST') {
      const created = {
        id: JOB_ID,
        organization_id: ORG_ID,
        ticket_id: TICKET_ID,
        device_id: DEVICE_ID,
        device_name: 'PSE-BOX-E2E',
        issued_by_user_id: PSE_ID,
        issued_by_display_name: 'Priya PSE',
        capability_id: 'diagnostic.log_pattern_analysis',
        capability_version: '1.0.0',
        status: 'succeeded',
        correlation_id: 'corr-e2e',
        parameters: { log_excerpt: '502 Bad Gateway', rule_set: 'all' },
        result: { total_matches: 1 },
        error_code: null,
        error_message: null,
        evidence_id: '77777777-7777-7777-7777-777777777777',
        sandbox_provider: 'docker',
        image_digest: 'sha256:' + 'a'.repeat(64),
        duration_ms: 45,
        claimed_at: '2026-12-04T10:00:01Z',
        started_at: '2026-12-04T10:00:01Z',
        completed_at: '2026-12-04T10:00:02Z',
        cancelled_at: null,
        expires_at: '2026-12-04T10:05:00Z',
        created_at: '2026-12-04T10:00:00Z',
      };
      jobs.unshift(created);
      return route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(created),
      });
    }

    return route.fulfill({
      status: 404,
      contentType: 'application/json',
      body: JSON.stringify({ detail: `Unhandled path ${path}` }),
    });
  });

  await page.goto('/login');
  await page.getByLabel(/Email/i).fill('pse@nexttrace.test');
  await page.getByLabel(/Password/i).fill('StrongPassword!123');
  await page.getByRole('button', { name: /Sign In/i }).click();

  await page.goto(`/internal/tickets/${TICKET_ID}`);
  await expect(page.getByText('Sandboxed Diagnostics')).toBeVisible();

  await page.getByLabel(/Supplied Log Excerpt/i).fill('502 Bad Gateway');
  await page.getByRole('button', { name: /Review & Launch Diagnostic/i }).click();
  await expect(page.getByTestId('diagnostic-confirmation-box')).toContainText('PSE-BOX-E2E');
  await page.getByRole('button', { name: /Confirm & Run Diagnostic/i }).click();

  await expect(page.getByText('succeeded', { exact: true })).toBeVisible();
  await expect(page.getByText(/Stored as internal evidence/i)).toBeVisible();
});
