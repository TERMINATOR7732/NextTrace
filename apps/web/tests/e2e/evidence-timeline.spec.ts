import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';

test('PSE records investigation evidence and views timeline while customer remains isolated (mocked API)', async ({
  page,
}) => {
  let actor: 'none' | 'pse' | 'customer' = 'none';
  const evidenceItems: Array<Record<string, unknown>> = [];
  const timelineEvents: Array<Record<string, unknown>> = [
    {
      id: 'tl-1',
      ticket_id: TICKET_ID,
      event_type: 'ticket_created',
      visibility: 'customer_visible',
      actor_user_id: 'cust-1',
      actor_display_name: 'Alex Rivera',
      is_system_event: false,
      summary: 'Ticket submitted via customer portal.',
      previous_value: null,
      new_value: 'new',
      created_at: '2026-12-04T09:00:00Z',
    },
  ];
  const ticketBase = {
    id: TICKET_ID,
    organization_id: ORG_ID,
    organization_name: 'Acme Corporation',
    organization_slug: 'acme-corp',
    reference: 'NT-EV0001',
    title: 'OIDC callback returns 502',
    product_service: 'Identity Gateway',
    category: 'integration',
    impact: 'high',
    status: 'open',
    priority: 'high',
    assigned_engineer_user_id: PSE_ID,
    assigned_engineer_display_name: 'Priya PSE',
    description: 'Users receive 502 after callback.',
    resolved_at: null,
    created_at: '2026-12-04T09:00:00Z',
    updated_at: '2026-12-04T09:00:00Z',
  };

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
              { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', role_key: 'customer_user' },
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
              id: ORG_ID,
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
                  { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', role_key: 'customer_user' },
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
                    id: ORG_ID,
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
        body: JSON.stringify({ csrf_token: 'ev-csrf', header_name: 'X-CSRF-Token' }),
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
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [ticketBase], total: 1, limit: 15, offset: 0 }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticketBase, messages: [], activity: timelineEvents }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/timeline` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          items: timelineEvents,
          total: timelineEvents.length,
          limit: 50,
          offset: 0,
        }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/evidence` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          items: evidenceItems,
          total: evidenceItems.length,
          limit: 50,
          offset: 0,
        }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/evidence` && method === 'POST') {
      const body = request.postDataJSON() as Record<string, string>;
      const record = {
        id: 'ev-1',
        organization_id: ORG_ID,
        ticket_id: TICKET_ID,
        category: body.category,
        classification: body.classification,
        visibility: 'internal_only',
        title: body.title,
        description: body.description,
        content: body.content,
        source_reference: body.source_reference ?? null,
        metadata: null,
        created_by_user_id: PSE_ID,
        created_by_display_name: 'Priya PSE',
        updated_by_user_id: null,
        updated_by_display_name: null,
        created_at: '2026-12-04T09:10:00Z',
        updated_at: '2026-12-04T09:10:00Z',
      };
      evidenceItems.push(record);
      timelineEvents.push({
        id: `tl-${timelineEvents.length + 1}`,
        ticket_id: TICKET_ID,
        event_type: 'evidence_added',
        visibility: 'internal_only',
        actor_user_id: PSE_ID,
        actor_display_name: 'Priya PSE',
        is_system_event: false,
        summary: `Evidence added (${body.category}): ${body.title}`,
        previous_value: null,
        new_value: body.classification,
        created_at: '2026-12-04T09:10:00Z',
      });
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(record) });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [ticketBase], total: 1, limit: 10, offset: 0 }),
      });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets/${TICKET_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticketBase, customer_replies: [] }),
      });
    }

    return route.fulfill({ status: 404, body: '{}' });
  });

  // 1. PSE logs in, opens ticket workspace, adds evidence, and sees it in timeline
  await page.goto('/login');
  await page.getByLabel('Work Email').fill('pse@nexttrace.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.getByRole('link', { name: 'OIDC callback returns 502' }).first().click();
  await expect(page.getByRole('heading', { name: 'Investigation Evidence' })).toBeVisible();

  await page.getByRole('button', { name: 'Add Evidence' }).click();
  await page.getByLabel('Evidence Category').selectOption('log_excerpt');
  await page.getByLabel('Classification').selectOption('relevant');
  await page.getByLabel('Evidence Title').fill('INTERNAL_EVIDENCE_502_TRACE');
  await page.getByLabel('Summary / Finding Description').fill('Upstream gateway timed out at 5000ms');
  await page.getByLabel('Safe Text Evidence').fill('status=502 upstream=idp.internal timeout=5000ms');
  await page.getByRole('button', { name: 'Save Evidence' }).click();

  await expect(
    page.getByRole('heading', { name: 'INTERNAL_EVIDENCE_502_TRACE' }),
  ).toBeVisible();
  await expect(page.getByText('Evidence added (log_excerpt): INTERNAL_EVIDENCE_502_TRACE')).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();

  // 2. Customer logs in and never sees internal evidence or internal timeline events
  await page.getByLabel('Work Email').fill('alex@acme.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('link', { name: 'OIDC callback returns 502' }).first().click();
  await expect(page.getByText('Users receive 502 after callback.')).toBeVisible();
  await expect(page.getByText('INTERNAL_EVIDENCE_502_TRACE')).toHaveCount(0);
});
