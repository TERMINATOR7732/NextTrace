import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';

test('customer can sign in, create a ticket, view detail, filter list, and sign out', async ({
  page,
}) => {
  let isAuthenticated = false;
  const tickets: Array<Record<string, unknown>> = [];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === '/api/v1/auth/me') {
      if (!isAuthenticated) {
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
          id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
          email: 'alex@acme.example',
          display_name: 'Alex Rivera',
          account_type: 'customer',
          status: 'active',
          organizations: [
            {
              id: ORG_ID,
              name: 'Acme Corporation',
              slug: 'acme-corp',
              role_key: 'customer_user',
            },
          ],
        }),
      });
    }

    if (path === '/api/v1/auth/login' && method === 'POST') {
      isAuthenticated = true;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
          email: 'alex@acme.example',
          display_name: 'Alex Rivera',
          account_type: 'customer',
          status: 'active',
          organizations: [
            {
              id: ORG_ID,
              name: 'Acme Corporation',
              slug: 'acme-corp',
              role_key: 'customer_user',
            },
          ],
        }),
      });
    }

    if (path === '/api/v1/auth/csrf' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          csrf_token: 'e2e-csrf-token',
          header_name: 'X-CSRF-Token',
        }),
      });
    }

    if (path === '/api/v1/auth/logout' && method === 'POST') {
      isAuthenticated = false;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'logged_out' }),
      });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets` && method === 'POST') {
      const payload = request.postDataJSON() as Record<string, string>;
      const ticket = {
        id: '22222222-2222-2222-2222-222222222222',
        organization_id: ORG_ID,
        reference: 'NT-E2E0000001',
        title: payload.title,
        product_service: payload.product_service,
        category: payload.category,
        impact: payload.impact,
        status: 'new',
        description: payload.description,
        assigned_engineer_display_name: null,
        resolved_at: null,
        created_at: '2026-12-03T12:00:00Z',
        updated_at: '2026-12-03T12:00:00Z',
      };
      tickets.unshift(ticket);
      return route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(ticket),
      });
    }

    if (path === `/api/v1/organizations/${ORG_ID}/tickets` && method === 'GET') {
      const statusParam = url.searchParams.get('status');
      const filtered = statusParam ? tickets.filter((t) => t.status === statusParam) : tickets;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          items: filtered,
          total: filtered.length,
          limit: 10,
          offset: 0,
        }),
      });
    }

    if (path.startsWith(`/api/v1/organizations/${ORG_ID}/tickets/`) && method === 'GET') {
      const id = path.split('/').pop();
      const found = tickets.find((t) => t.id === id);
      if (!found) {
        return route.fulfill({
          status: 404,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Ticket not found.' }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(found),
      });
    }

    return route.fulfill({ status: 404, body: '{}' });
  });

  await page.goto('/portal');
  await expect(page.getByRole('heading', { name: 'Sign in to NextTrace' })).toBeVisible();

  await page.getByLabel('Work Email').fill('alex@acme.example');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await expect(page.getByRole('heading', { name: 'Support Tickets', exact: true })).toBeVisible();
  await expect(page.getByText('No support tickets yet')).toBeVisible();

  await page.getByRole('link', { name: 'New Ticket' }).click();
  await expect(page.getByRole('heading', { name: 'Submit Support Ticket' })).toBeVisible();

  await page.getByLabel('Title').fill('Telemetry ingestion lag on EU cluster');
  await page.getByLabel('Product / Service').fill('Telemetry Ingest');
  await page.getByLabel('Category').selectOption('performance');
  await page.getByLabel('Impact').selectOption('high');
  await page
    .getByLabel('Description')
    .fill('Metrics ingestion delayed by 12 minutes since 10:00 UTC.');
  await page.getByRole('button', { name: 'Submit Ticket' }).click();

  await expect(page.getByText('NT-E2E0000001')).toBeVisible();
  await expect(page.getByText('Telemetry ingestion lag on EU cluster')).toBeVisible();
  await expect(page.getByText('Unassigned')).toBeVisible();

  await page
    .getByRole('navigation', { name: 'Breadcrumb' })
    .getByRole('link', { name: 'Support Tickets' })
    .click();
  await expect(page.getByText('NT-E2E0000001')).toBeVisible();

  await page.getByLabel('Filter by status').selectOption('resolved');
  await expect(page.getByText('No tickets match this status')).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to NextTrace' })).toBeVisible();
});
