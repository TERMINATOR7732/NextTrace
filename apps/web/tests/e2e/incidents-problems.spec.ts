import { expect, test } from '@playwright/test';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const INC_ID = '44444444-4444-4444-4444-444444444444';
const MGR_ID = '33333333-3333-3333-3333-333333333333';

test('Support Manager views incidents, approves PIR, and transitions status (mocked API)', async ({
  page,
}) => {
  let loggedIn = false;
  let pirStatus: 'in_review' | 'approved' = 'in_review';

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
        'support.incidents.read',
        'support.incidents.manage',
        'support.incidents.publish',
        'support.problems.read',
        'support.problems.manage',
        'support.postmortems.review',
        'support.postmortems.publish',
      ],
      support_organizations: [
        { id: ORG_ID, name: 'Acme Corporation', slug: 'acme-corp', expires_at: '2026-12-05T00:00:00Z' },
      ],
    };

    const incSummary = {
      id: INC_ID,
      reference: 'INC-20261204-E2E001',
      title: 'Edge Gateway Latency Spike',
      severity: 'sev2',
      status: 'mitigating',
      category: 'availability',
      affected_services: ['edge-gateway'],
      is_shared: false,
      detected_at: '2026-12-04T10:00:00Z',
      resolved_at: null,
      owner_user_id: MGR_ID,
      owner_name: 'Maya Manager',
      commander_user_id: MGR_ID,
      commander_name: 'Maya Manager',
      organization_count: 1,
      linked_ticket_count: 0,
      created_at: '2026-12-04T10:00:00Z',
      updated_at: '2026-12-04T10:15:00Z',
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
    if (path === '/api/v1/internal/incidents' && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([incSummary]),
      });
    }
    if (path === `/api/v1/internal/incidents/${INC_ID}` && method === 'GET') {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ...incSummary,
          description: 'Latency above 2s in EU-West',
          impact_description: null,
          mitigation_summary: null,
          started_at: null,
          mitigated_at: null,
          closed_at: null,
          created_by_user_id: MGR_ID,
          organizations: [],
          linked_tickets: [],
          linked_evidence: [],
          timeline: [],
          customer_updates: [],
          linked_problem_ids: [],
          post_incident_review: {
            id: '99999999-9999-9999-9999-999999999999',
            incident_id: INC_ID,
            status: pirStatus,
            summary: 'Edge latency spike',
            customer_service_impact: 'Slow API responses',
            timeline_summary: '10:00 detected',
            detection_method: 'APM alert',
            root_cause: null,
            contributing_factors: null,
            what_went_well: null,
            what_went_poorly: null,
            author_user_id: MGR_ID,
            reviewer_user_id: null,
            submitted_at: '2026-12-04T11:00:00Z',
            reviewed_at: null,
            review_notes: null,
            published_at: null,
            published_by_user_id: null,
            actions: [],
            created_at: '2026-12-04T10:30:00Z',
            updated_at: '2026-12-04T11:00:00Z',
          },
        }),
      });
    }
    if (path === `/api/v1/internal/incidents/${INC_ID}/postmortem/review` && method === 'POST') {
      pirStatus = 'approved';
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'approved' }),
      });
    }

    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({}),
    });
  });

  await page.goto('/login');
  await page.getByLabel('Email').fill('mgr@nexttrace.test');
  await page.getByLabel('Password').fill('StrongPassword!123');
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.goto('/internal/incidents');
  await expect(page.getByText('INC-20261204-E2E001 — Edge Gateway Latency Spike')).toBeVisible();
  await page.getByText('INC-20261204-E2E001 — Edge Gateway Latency Spike').click();

  await expect(page.getByRole('heading', { name: 'Edge Gateway Latency Spike' })).toBeVisible();
  await page.getByRole('button', { name: 'Approve PIR' }).click();
  await expect(page.getByText('approved')).toBeVisible();
});
