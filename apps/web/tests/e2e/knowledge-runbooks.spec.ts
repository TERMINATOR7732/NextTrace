import { expect, test } from '@playwright/test';

const ART_ID = 'aaaa1111-1111-1111-1111-111111111111';
const MGR_ID = '33333333-3333-3333-3333-333333333333';

test('Support Manager searches knowledge articles and publishes approved article (mocked API)', async ({
  page,
}) => {
  let loggedIn = false;
  let status: 'approved' | 'published' = 'approved';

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
        'support.tickets.read',
        'support.knowledge.read',
        'support.knowledge.manage',
        'support.knowledge.review',
        'support.knowledge.publish',
        'support.runbooks.read',
      ],
      support_organizations: [],
    };

    const summary = {
      id: ART_ID,
      reference: 'KB-20261205-E2E001',
      article_type: 'troubleshooting_guide',
      category: 'networking',
      product_service: 'api-gateway',
      visibility: 'customer_visible',
      organization_id: null,
      is_archived: false,
      superseded_by_article_id: null,
      latest_version_number: 1,
      latest_status: status,
      title: 'Edge 502 Troubleshooting',
      summary: 'Diagnose 502 responses.',
      tags: ['502'],
      published_version_number: status === 'published' ? 1 : null,
      last_reviewed_at: null,
      next_review_due_at: null,
      is_review_overdue: false,
      updated_at: '2026-12-05T10:00:00Z',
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
        body: JSON.stringify({ user: mgrUser }),
      });
    }
    if (path === '/api/v1/auth/me') {
      return route.fulfill({
        status: loggedIn ? 200 : 401,
        contentType: 'application/json',
        body: JSON.stringify(loggedIn ? mgrUser : { detail: 'Unauthorized' }),
      });
    }
    if (path === '/api/v1/internal/knowledge/articles' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([summary]),
      });
    }
    if (path === `/api/v1/internal/knowledge/articles/${ART_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ...summary,
          current_published_revision_id: status === 'published' ? 'rev-1' : null,
          revisions: [
            {
              id: 'rev-1',
              article_id: ART_ID,
              version_number: 1,
              title: 'Edge 502 Troubleshooting',
              summary: 'Diagnose 502 responses.',
              body: 'Verify upstream TLS handshake.',
              tags: ['502'],
              status,
              is_immutable: status === 'published',
              author_user_id: 'other',
              author_name: 'Pete PSE',
              reviewer_user_id: MGR_ID,
              reviewer_name: 'Maya Manager',
              review_notes: null,
              submitted_at: '2026-12-05T09:00:00Z',
              reviewed_at: '2026-12-05T09:30:00Z',
              published_at: status === 'published' ? '2026-12-05T10:05:00Z' : null,
              source_ticket_id: null,
              created_at: '2026-12-05T08:00:00Z',
              updated_at: '2026-12-05T09:30:00Z',
            },
          ],
          events: [],
          links: [],
          feedback_summary: {
            helpful_count: 0,
            not_helpful_count: 0,
            outdated_report_count: 0,
            incorrect_report_count: 0,
          },
        }),
      });
    }
    if (path === `/api/v1/internal/knowledge/articles/${ART_ID}/publish` && method === 'POST') {
      status = 'published';
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ...summary,
          latest_status: 'published',
          published_version_number: 1,
          current_published_revision_id: 'rev-1',
          revisions: [],
          events: [],
          links: [],
          feedback_summary: {
            helpful_count: 0,
            not_helpful_count: 0,
            outdated_report_count: 0,
            incorrect_report_count: 0,
          },
        }),
      });
    }

    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({}) });
  });

  await page.goto('/login');
  await page.getByLabel('Email').fill('mgr@nexttrace.test');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.goto('/internal/knowledge');
  await expect(page.getByText('KB-20261205-E2E001 — Edge 502 Troubleshooting')).toBeVisible();
  await page.getByText('KB-20261205-E2E001 — Edge 502 Troubleshooting').click();

  await expect(page.getByRole('heading', { name: 'Edge 502 Troubleshooting' })).toBeVisible();
  await page.getByLabel('I confirm this article is sanitized for customer visibility').check();
  await page.getByRole('button', { name: 'Publish Article' }).click();
  await expect(page.getByText(/v1 \(published\)/)).toBeVisible();
});
