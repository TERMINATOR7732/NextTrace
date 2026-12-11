import { expect, test } from '@playwright/test';

const ADMIN_USER = {
  id: 'admin-e2e-1',
  email: 'admin@nexttrace.io',
  display_name: 'Platform Admin',
  account_type: 'internal',
  status: 'active',
  global_roles: ['platform_admin', 'product_support_engineer'],
  permissions: ['platform.organizations.read', 'platform.users.manage', 'support.tickets.read'],
  organizations: [],
};

test('Platform Admin navigates admin overview, organizations, users, grants, and operations (mocked API)', async ({
  page,
}) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    const json = (data: unknown, status = 200) =>
      route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) });

    if (p === '/api/v1/auth/me') return json(ADMIN_USER);
    if (p === '/api/v1/auth/csrf') return json({ csrf_token: 'e2e-csrf' });
    if (p === '/api/v1/notifications/unread-count') return json({ unread_count: 0 });
    if (p === '/api/v1/internal/admin/summary') {
      return json({
        organization_count: 2,
        user_count: 5,
        active_membership_count: 3,
        active_support_grant_count: 1,
        database_status: 'ok',
        storage_status: 'ok',
      });
    }
    if (p === '/api/v1/internal/admin/organizations') {
      return json({
        items: [
          {
            id: 'org-1',
            name: 'Acme Cloud Demo',
            slug: 'acme-cloud',
            status: 'active',
            active_member_count: 3,
            active_grant_count: 1,
            created_at: '2026-12-01T00:00:00Z',
            updated_at: '2026-12-08T00:00:00Z',
          },
        ],
        total: 1,
      });
    }
    if (p === '/api/v1/internal/admin/users') {
      return json({
        items: [
          {
            id: ADMIN_USER.id,
            email: ADMIN_USER.email,
            display_name: ADMIN_USER.display_name,
            account_type: 'internal',
            status: 'active',
            global_roles: ['platform_admin'],
            memberships: [],
            created_at: '2026-12-01T00:00:00Z',
          },
        ],
        total: 1,
      });
    }
    if (p === '/api/v1/internal/admin/support-grants') {
      return json({
        items: [
          {
            id: 'grant-1',
            organization_id: 'org-1',
            organization_name: 'Acme Cloud Demo',
            organization_slug: 'acme-cloud',
            internal_user_id: 'pse-1',
            internal_user_email: 'pse@nexttrace.io',
            internal_user_display_name: 'Jordan Chen',
            granted_by_user_id: ADMIN_USER.id,
            granted_by_display_name: ADMIN_USER.display_name,
            reason: 'Escalated TLS diagnosis',
            expires_at: '2026-12-20T00:00:00Z',
            revoked_at: null,
            created_at: '2026-12-08T00:00:00Z',
            status: 'active',
          },
        ],
        total: 1,
      });
    }
    if (p === '/api/v1/internal/operations/health') {
      return json({
        service: 'NextTrace',
        environment: 'staging',
        database: { status: 'ok' },
        storage: { provider: 'local', status: 'ok' },
        workers: [],
        notifications_queue: {
          pending_count: 0,
          processing_count: 0,
          delivered_count: 4,
          failed_count: 0,
          permanently_failed_count: 0,
          expired_lease_count: 0,
          recent_error_codes: [],
        },
        sla_scheduler: {
          active_instances: 2,
          breached_instances: 0,
          unacknowledged_escalations: 0,
        },
        config_posture: { app_env: 'staging', csrf_secret_configured: true },
      });
    }
    return route.continue();
  });

  await page.goto('/internal/admin');
  await expect(page.getByRole('heading', { name: 'Platform Administration' })).toBeVisible();

  await page.getByRole('link', { name: 'Organizations', exact: true }).click();
  await expect(page.getByText('Acme Cloud Demo')).toBeVisible();

  await page.getByRole('link', { name: 'Users', exact: true }).click();
  await expect(page.getByText('admin@nexttrace.io').last()).toBeVisible();

  await page.getByRole('link', { name: 'Support Grants', exact: true }).click();
  await expect(page.getByText('Escalated TLS diagnosis')).toBeVisible();

  await page.getByRole('link', { name: 'Operations Health', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Operations Dashboard' })).toBeVisible();
});
