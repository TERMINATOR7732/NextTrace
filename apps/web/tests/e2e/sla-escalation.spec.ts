import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const MGR_ID = '33333333-3333-3333-3333-333333333333';
const ESC_ID = '88888888-8888-8888-8888-888888888888';

test('Support Manager views ticket SLA, acknowledges escalation, and manages SLA policies (mocked API)', async ({
  page,
}) => {
  let loggedIn = false;
  let escStatus: 'open' | 'acknowledged' = 'open';

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    const mgrUser = {
      id: MGR_ID,
      email: 'mgr@nexttrace.test',
      display_name: 'Maya Manager',
      account_type: 'internal',
      status: 'active',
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
        body: JSON.stringify(mgrUser),
      });
    }
    if (path === '/api/v1/auth/me') {
      if (!loggedIn) {
        return route.fulfill({ status: 401, contentType: 'application/json', body: '{}' });
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(mgrUser),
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
          reference: 'NT-8001',
          title: 'Latency spike',
          product_service: 'Core API',
          category: 'performance',
          impact: 'high',
          status: 'open',
          priority: 'urgent',
          assigned_engineer_user_id: null,
          assigned_engineer_display_name: null,
          description: 'Slow',
          resolved_at: null,
          created_at: '2026-12-04T09:00:00Z',
          updated_at: '2026-12-04T09:00:00Z',
          messages: [],
        }),
      });
    }
    if (path.endsWith('/timeline') || path.endsWith('/evidence')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [], total: 0 }),
      });
    }
    if (path === '/api/v1/internal/assignees') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
    }
    if (path === `/api/v1/internal/tickets/${TICKET_ID}/sla`) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'sla-1',
          organization_id: ORG_ID,
          ticket_id: TICKET_ID,
          sla_policy_id: 'pol-1',
          policy_name: 'Enterprise Urgent',
          policy_version: 1,
          first_response_deadline_at: '2026-12-04T09:30:00Z',
          resolution_deadline_at: '2026-12-04T11:00:00Z',
          first_response_met_at: null,
          resolution_met_at: null,
          first_response_breached_at: '2026-12-04T09:30:00Z',
          resolution_breached_at: null,
          first_response_status: 'breached',
          resolution_status: 'active',
          first_response_remaining_seconds: -600,
          resolution_remaining_seconds: 3600,
          is_paused: false,
          paused_at: null,
          accumulated_paused_seconds: 0,
          last_calculated_at: '2026-12-04T10:00:00Z',
        }),
      });
    }
    if (path === `/api/v1/internal/tickets/${TICKET_ID}/sla/events`) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
    }
    if (path === '/api/v1/internal/escalations' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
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
      });
    }
    if (path === `/api/v1/internal/escalations/${ESC_ID}/acknowledge` && method === 'POST') {
      escStatus = 'acknowledged';
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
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
      });
    }
    if (path === `/api/v1/internal/organizations/${ORG_ID}/sla/summary`) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          organization_id: ORG_ID,
          total_tracked: 5,
          active_count: 3,
          paused_count: 1,
          response_met_count: 2,
          response_breached_count: 1,
          resolution_met_count: 1,
          resolution_breached_count: 0,
          open_escalations_count: 1,
        }),
      });
    }
    if (
      path.endsWith('/sla/policies') ||
      path.endsWith('/sla/calendars') ||
      path.endsWith('/sla/escalation-policies')
    ) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' });
    }

    return route.fulfill({ status: 404, contentType: 'application/json', body: '{}' });
  });

  await page.goto('/login');
  await page.getByLabel(/Email/i).fill('mgr@nexttrace.test');
  await page.getByLabel(/Password/i).fill('StrongPassword!123');
  await page.getByRole('button', { name: /Sign In/i }).click();

  await page.goto(`/internal/tickets/${TICKET_ID}`);
  await expect(page.getByText(/Enterprise Urgent \(v1\)/i)).toBeVisible();
  await page.getByRole('button', { name: /Acknowledge/i }).click();
  await expect(page.getByText('acknowledged', { exact: true })).toBeVisible();

  await page.getByRole('link', { name: /SLA & Escalations/i }).click();
  await expect(page.getByText('SLA & Escalation Management')).toBeVisible();
  await expect(page.getByText('Tracked Tickets')).toBeVisible();
});
