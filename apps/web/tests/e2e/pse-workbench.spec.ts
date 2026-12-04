import { expect, test } from '@playwright/test';

const ORG_A_ID = '11111111-1111-1111-1111-111111111111';
const ORG_B_ID = '44444444-4444-4444-4444-444444444444';
const TICKET_A_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';

test('PSE workbench views, triage filters, workspace actions, and scope isolation', async ({
  page,
}) => {
  let actor: 'none' | 'pse' | 'customer' = 'none';
  let ticketA = {
    id: TICKET_A_ID,
    organization_id: ORG_A_ID,
    organization_name: 'Acme Corporation',
    organization_slug: 'acme-corp',
    reference: 'NT-WB0001',
    title: 'OIDC callback returns 502',
    product_service: 'Identity Gateway',
    category: 'integration',
    impact: 'high',
    status: 'new',
    priority: 'urgent',
    assigned_engineer_user_id: PSE_ID,
    assigned_engineer_display_name: 'Priya PSE',
    description: '502 Bad Gateway on OIDC callback.',
    resolved_at: null,
    created_at: '2026-12-04T08:00:00Z',
    updated_at: '2026-12-04T08:00:00Z',
  };
  const messages: Array<Record<string, unknown>> = [];
  const activity: Array<Record<string, unknown>> = [];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === '/api/v1/auth/me') {
      if (actor === 'none') {
        return route.fulfill({ status: 401, contentType: 'application/json', body: '{}' });
      }
      if (actor === 'customer') {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            id: 'cust-1',
            email: 'alex@acme.example',
            display_name: 'Alex Rivera',
            account_type: 'customer',
            status: 'active',
            organizations: [
              { id: ORG_A_ID, name: 'Acme Corporation', slug: 'acme-corp', role_key: 'customer_user' },
            ],
            global_roles: [],
            permissions: [],
            support_organizations: [],
          }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: PSE_ID,
          email: 'pse@nexttrace.example',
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
          ],
          support_organizations: [
            {
              id: ORG_A_ID,
              name: 'Acme Corporation',
              slug: 'acme-corp',
              expires_at: '2026-12-05T00:00:00Z',
            },
          ],
        }),
      });
    }

    if (path === '/api/v1/auth/login' && method === 'POST') {
      const body = request.postDataJSON() as { email: string };
      actor = body.email === 'alex@acme.example' ? 'customer' : 'pse';
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(
          actor === 'customer'
            ? {
                id: 'cust-1',
                email: 'alex@acme.example',
                display_name: 'Alex Rivera',
                account_type: 'customer',
                status: 'active',
                organizations: [
                  { id: ORG_A_ID, name: 'Acme Corporation', slug: 'acme-corp', role_key: 'customer_user' },
                ],
                global_roles: [],
                permissions: [],
                support_organizations: [],
              }
            : {
                id: PSE_ID,
                email: 'pse@nexttrace.example',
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
                ],
                support_organizations: [
                  {
                    id: ORG_A_ID,
                    name: 'Acme Corporation',
                    slug: 'acme-corp',
                    expires_at: '2026-12-05T00:00:00Z',
                  },
                ],
              },
        ),
      });
    }

    if (path === '/api/v1/auth/csrf') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ csrf_token: 'wb-csrf', header_name: 'X-CSRF-Token' }),
      });
    }

    if (path === '/api/v1/auth/logout' && method === 'POST') {
      actor = 'none';
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'logged_out' }),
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

    if (path === '/api/v1/internal/assignees') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          { id: PSE_ID, display_name: 'Priya PSE', role_keys: ['product_support_engineer'] },
        ]),
      });
    }

    if (path === '/api/v1/internal/tickets' && method === 'GET') {
      const orgFilter = url.searchParams.get('organization_id');
      if (orgFilter === ORG_B_ID) {
        return route.fulfill({
          status: 403,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Insufficient permissions' }),
        });
      }
      const search = url.searchParams.get('search')?.toLowerCase() ?? '';
      const prio = url.searchParams.get('priority') ?? '';
      const matches =
        (!search ||
          ticketA.reference.toLowerCase().includes(search) ||
          ticketA.title.toLowerCase().includes(search)) &&
        (!prio || ticketA.priority === prio);
      const items = matches ? [ticketA] : [];
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items, total: items.length, limit: 15, offset: 0 }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_A_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticketA, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_A_ID}/assignment` && method === 'PATCH') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticketA, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_A_ID}/status` && method === 'PATCH') {
      const body = request.postDataJSON() as { status: string };
      ticketA = { ...ticketA, status: body.status };
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticketA, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_A_ID}/messages` && method === 'POST') {
      const body = request.postDataJSON() as { visibility: string; body: string };
      const msg = {
        id: `msg-${messages.length + 1}`,
        ticket_id: TICKET_A_ID,
        author_user_id: PSE_ID,
        author_display_name: 'Priya PSE',
        visibility: body.visibility,
        body: body.body,
        created_at: '2026-12-04T08:05:00Z',
      };
      messages.push(msg);
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(msg) });
    }

    return route.fulfill({ status: 404, body: '{}' });
  });

  // 1-2. PSE logs in and lands on Workbench, then opens My Queue
  await page.goto('/login');
  await page.getByLabel('Work Email').fill('pse@nexttrace.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await expect(page.getByRole('heading', { name: 'Welcome, Priya PSE' })).toBeVisible();
  await page.getByRole('link', { name: 'My Queue' }).first().click();
  await expect(page.getByRole('heading', { name: 'Internal Ticket Queue' })).toBeVisible();
  await expect(page.getByText('NT-WB0001')).toBeVisible();

  // 3-5. Switch to Team Queue, filter by priority, and search by ticket reference
  await page.getByRole('tab', { name: 'Team Queue' }).click();
  await page.getByLabel('Filter by priority').selectOption('urgent');
  await page.getByLabel('Search tickets').fill('NT-WB0001');
  await expect(page.getByText('OIDC callback returns 502')).toBeVisible();

  // 6-10. Open ticket workspace, save assignment, transition status, add internal note & reply
  await page.getByRole('link', { name: 'OIDC callback returns 502' }).click();
  await expect(page.getByText('Workflow Controls')).toBeVisible();

  await page.getByRole('button', { name: 'Save' }).click();
  await page.getByRole('button', { name: 'Apply' }).click();
  await expect(page.getByText('Open')).toBeVisible();

  await page.getByLabel('Message body').fill('Internal upstream trace checked.');
  await page.getByRole('button', { name: 'Post Internal Note' }).click();
  await expect(page.getByText('Internal upstream trace checked.')).toBeVisible();

  await page.getByLabel('Customer Reply (Visible to Customer)').check();
  await page.getByLabel('Message body').fill('Please retry OIDC sign-in now.');
  await page.getByRole('button', { name: 'Send Customer Reply' }).click();
  await expect(page.getByText('Please retry OIDC sign-in now.')).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();

  // 11. Customer cannot access /internal workbench
  await page.getByLabel('Work Email').fill('alex@acme.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.goto('/internal');
  await expect(page.getByText('Forbidden — Internal Support Access Required')).toBeVisible();
});
