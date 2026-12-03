import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';
const PSE_ID = '33333333-3333-3333-3333-333333333333';

test('customer vs internal PSE workflow with message visibility separation', async ({ page }) => {
  let actor: 'none' | 'customer' | 'pse_with_grant' | 'pse_no_grant' = 'none';
  let ticket: Record<string, unknown> | null = null;
  const messages: Array<Record<string, unknown>> = [];
  const activity: Array<Record<string, unknown>> = [];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === '/api/v1/auth/me') {
      if (actor === 'none') {
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Not authenticated' }),
        });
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
          support_organizations:
            actor === 'pse_with_grant'
              ? [
                  {
                    id: ORG_ID,
                    name: 'Acme Corporation',
                    slug: 'acme-corp',
                    expires_at: '2026-12-05T00:00:00Z',
                  },
                ]
              : [],
        }),
      });
    }

    if (path === '/api/v1/auth/login' && method === 'POST') {
      const payload = request.postDataJSON() as { email: string };
      if (payload.email === 'alex@acme.example') {
        actor = 'customer';
      } else if (payload.email === 'nogrant@nexttrace.example') {
        actor = 'pse_no_grant';
      } else {
        actor = 'pse_with_grant';
      }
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
                email: payload.email,
                display_name: actor === 'pse_no_grant' ? 'NoGrant PSE' : 'Priya PSE',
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
                support_organizations:
                  actor === 'pse_with_grant'
                    ? [
                        {
                          id: ORG_ID,
                          name: 'Acme Corporation',
                          slug: 'acme-corp',
                          expires_at: '2026-12-05T00:00:00Z',
                        },
                      ]
                    : [],
              },
        ),
      });
    }

    if (path === '/api/v1/auth/csrf') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ csrf_token: 'e2e-csrf', header_name: 'X-CSRF-Token' }),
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

    if (path === `/api/v1/organizations/${ORG_ID}/tickets` && method === 'POST') {
      const body = request.postDataJSON() as Record<string, string>;
      ticket = {
        id: TICKET_ID,
        organization_id: ORG_ID,
        organization_name: 'Acme Corporation',
        organization_slug: 'acme-corp',
        reference: 'NT-M03E2E01',
        title: body.title,
        product_service: body.product_service,
        category: body.category,
        impact: body.impact,
        status: 'new',
        priority: 'normal',
        assigned_engineer_user_id: null,
        assigned_engineer_display_name: null,
        description: body.description,
        resolved_at: null,
        created_at: '2026-12-03T12:00:00Z',
        updated_at: '2026-12-03T12:00:00Z',
      };
      activity.push({
        id: 'act-1',
        ticket_id: TICKET_ID,
        actor_user_id: 'cust-1',
        actor_display_name: 'Alex Rivera',
        event_type: 'ticket_created',
        visibility: 'customer_visible',
        summary: 'Ticket submitted via customer portal.',
        previous_value: null,
        new_value: 'new',
        created_at: '2026-12-03T12:00:00Z',
      });
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(ticket) });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: ticket ? [ticket] : [], total: ticket ? 1 : 0, limit: 10, offset: 0 }),
      });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets/${TICKET_ID}` && method === 'GET') {
      const customerReplies = messages
        .filter((m) => m.visibility === 'customer_reply')
        .map((m) => ({
          id: m.id,
          author_display_name: m.author_display_name,
          body: m.body,
          created_at: m.created_at,
        }));
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticket, customer_replies: customerReplies }),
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
      const items = actor === 'pse_with_grant' && ticket ? [ticket] : [];
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items, total: items.length, limit: 15, offset: 0 }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}` && method === 'GET') {
      if (actor === 'pse_no_grant') {
        return route.fulfill({
          status: 403,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Insufficient permissions' }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticket, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/assignment` && method === 'PATCH') {
      ticket = {
        ...ticket,
        assigned_engineer_user_id: PSE_ID,
        assigned_engineer_display_name: 'Priya PSE',
      };
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticket, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/status` && method === 'PATCH') {
      const body = request.postDataJSON() as { status: string };
      ticket = { ...ticket, status: body.status };
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...ticket, messages, activity }),
      });
    }

    if (path === `/api/v1/internal/tickets/${TICKET_ID}/messages` && method === 'POST') {
      const body = request.postDataJSON() as { visibility: string; body: string };
      const msg = {
        id: `msg-${messages.length + 1}`,
        ticket_id: TICKET_ID,
        author_user_id: PSE_ID,
        author_display_name: 'Priya PSE',
        visibility: body.visibility,
        body: body.body,
        created_at: '2026-12-03T12:10:00Z',
      };
      messages.push(msg);
      return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(msg) });
    }

    return route.fulfill({ status: 404, body: '{}' });
  });

  // 1-2. Customer logs in, creates ticket, and is forbidden from /internal/tickets
  await page.goto('/login');
  await page.getByLabel('Work Email').fill('alex@acme.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.getByRole('link', { name: 'New Ticket' }).click();
  await page.getByLabel('Title').fill('OIDC callback 502 error');
  await page.getByLabel('Product / Service').fill('Identity Gateway');
  await page.getByLabel('Description').fill('Users see 502 Bad Gateway after OIDC callback.');
  await page.getByRole('button', { name: 'Submit Ticket' }).click();
  await expect(page.getByText('NT-M03E2E01')).toBeVisible();

  await page.goto('/internal/tickets');
  await expect(page.getByText('Forbidden — Internal Support Access Required')).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();

  // 3-9. PSE logs in with valid support grant, opens ticket, assigns, transitions, posts internal note & customer reply
  await page.getByLabel('Work Email').fill('pse@nexttrace.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await expect(page.getByRole('heading', { name: 'Internal Ticket Queue' })).toBeVisible();
  await page.getByRole('link', { name: 'OIDC callback 502 error' }).click();
  await expect(page.getByText('Workflow Controls')).toBeVisible();

  await page.getByLabel('Assigned Engineer').selectOption(PSE_ID);
  await page.getByRole('button', { name: 'Save' }).click();
  await page.getByRole('button', { name: 'Apply' }).click();
  await expect(page.getByText('Open')).toBeVisible();

  await page.getByLabel('Message body').fill('INTERNAL_ONLY_DIAGNOSTIC_NOTE');
  await page.getByRole('button', { name: 'Post Internal Note' }).click();
  await expect(page.getByText('INTERNAL_ONLY_DIAGNOSTIC_NOTE')).toBeVisible();

  await page.getByLabel('Customer Reply (Visible to Customer)').check();
  await page.getByLabel('Message body').fill('We identified the upstream timeout and are deploying a fix.');
  await page.getByRole('button', { name: 'Send Customer Reply' }).click();
  await expect(
    page.getByText('We identified the upstream timeout and are deploying a fix.'),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();

  // 10. Customer logs back in: sees customer reply, NEVER sees internal note
  await page.getByLabel('Work Email').fill('alex@acme.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('link', { name: 'OIDC callback 502 error' }).click();
  await expect(
    page.getByText('We identified the upstream timeout and are deploying a fix.'),
  ).toBeVisible();
  await expect(page.getByText('INTERNAL_ONLY_DIAGNOSTIC_NOTE')).toHaveCount(0);
  await page.getByRole('button', { name: 'Sign out' }).click();

  // 11. PSE without valid support grant cannot access the ticket
  await page.getByLabel('Work Email').fill('nogrant@nexttrace.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.goto(`/internal/tickets/${TICKET_ID}`);
  await expect(page.getByText('Unable to open ticket workspace')).toBeVisible();
});
