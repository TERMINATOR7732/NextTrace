import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const ART_ID = 'aaaa1111-1111-1111-1111-111111111111';
const SESS_ID = 'bbbb2222-2222-2222-2222-222222222222';
const MGR_ID = '33333333-3333-3333-3333-333333333333';

function makeManager() {
  return {
    id: MGR_ID,
    email: 'mgr@nexttrace.test',
    display_name: 'Maya Manager',
    account_type: 'internal' as const,
    status: 'active' as const,
    organizations: [],
    global_roles: ['support_manager'],
    permissions: [
      'support.tickets.read',
      'support.knowledge.read',
      'support.knowledge.manage',
      'support.knowledge.review',
      'support.knowledge.publish',
      'support.runbooks.read',
      'support.runbooks.manage',
      'support.runbooks.execute',
      'support.runbooks.review',
    ],
    support_organizations: [],
  };
}

describe('M10 Knowledge Base & Runbook UI', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('requires confirmation before publishing customer-visible article and shows version history', async () => {
    const articleDetail = {
      id: ART_ID,
      reference: 'KB-20261205-000001',
      article_type: 'troubleshooting_guide',
      category: 'networking',
      product_service: 'api-gateway',
      visibility: 'customer_visible',
      organization_id: null,
      is_archived: false,
      superseded_by_article_id: null,
      latest_version_number: 1,
      latest_status: 'approved',
      title: 'Gateway 502 Guide',
      summary: 'Troubleshoot 502 errors.',
      tags: ['502'],
      published_version_number: null,
      last_reviewed_at: null,
      next_review_due_at: null,
      is_review_overdue: false,
      updated_at: '2026-12-05T10:00:00Z',
      current_published_revision_id: null,
      revisions: [
        {
          id: 'rev-1',
          article_id: ART_ID,
          version_number: 1,
          title: 'Gateway 502 Guide',
          summary: 'Troubleshoot 502 errors.',
          body: 'Check TLS handshake timeout.',
          tags: ['502'],
          status: 'approved',
          is_immutable: false,
          author_user_id: 'other-user',
          author_name: 'Pete PSE',
          reviewer_user_id: MGR_ID,
          reviewer_name: 'Maya Manager',
          review_notes: null,
          submitted_at: '2026-12-05T09:00:00Z',
          reviewed_at: '2026-12-05T09:30:00Z',
          published_at: null,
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
    };

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(makeManager()), { status: 200 });
        }
        if (url.endsWith(`/internal/knowledge/articles/${ART_ID}`)) {
          return new Response(JSON.stringify(articleDetail), { status: 200 });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );

    const router = createMemoryRouter(appRoutes, {
      initialEntries: [`/internal/knowledge/${ART_ID}`],
    });
    render(<RouterProvider router={router} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Gateway 502 Guide' })).toBeInTheDocument();
    });
    expect(screen.getByText('Version History (1)')).toBeInTheDocument();

    const publishBtn = screen.getByRole('button', { name: 'Publish Article' });
    expect(publishBtn).toBeDisabled();

    fireEvent.click(
      screen.getByLabelText('I confirm this article is sanitized for customer visibility'),
    );
    expect(publishBtn).toBeEnabled();
  });

  it('enforces mandatory step handling in Runbook Execution UI', async () => {
    const session = {
      id: SESS_ID,
      runbook_id: 'rb-1',
      runbook_reference: 'RBK-20261205-000001',
      runbook_title: 'Gateway Recovery Checklist',
      runbook_revision_id: 'rbrev-1',
      runbook_version_number: 1,
      ticket_id: null,
      incident_id: null,
      organization_id: null,
      executed_by_user_id: MGR_ID,
      executor_name: 'Maya Manager',
      status: 'in_progress',
      current_step_order: 1,
      outcome_summary: null,
      cancellation_reason: null,
      started_at: '2026-12-05T10:00:00Z',
      completed_at: null,
      steps: [
        {
          id: 'se-1',
          runbook_step_id: 'st-1',
          step_order: 1,
          step_type: 'check',
          title: 'Mandatory health check',
          instructions: 'Inspect dashboard.',
          expected_result: 'Healthy',
          validation_instructions: null,
          is_mandatory: true,
          diagnostic_capability_id: null,
          status: 'pending',
          notes: null,
          skip_reason: null,
          failure_reason: null,
          user_confirmed_at: null,
          validation_result: null,
          validation_source: 'none',
          validated_at: null,
        },
        {
          id: 'se-2',
          runbook_step_id: 'st-2',
          step_order: 2,
          step_type: 'instruction',
          title: 'Optional cache warm',
          instructions: 'Warm cache.',
          expected_result: null,
          validation_instructions: null,
          is_mandatory: false,
          diagnostic_capability_id: null,
          status: 'pending',
          notes: null,
          skip_reason: null,
          failure_reason: null,
          user_confirmed_at: null,
          validation_result: null,
          validation_source: 'none',
          validated_at: null,
        },
      ],
    };

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url.endsWith('/auth/me')) {
          return new Response(JSON.stringify(makeManager()), { status: 200 });
        }
        if (url.endsWith(`/internal/runbook-sessions/${SESS_ID}`)) {
          return new Response(JSON.stringify(session), { status: 200 });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );

    const router = createMemoryRouter(appRoutes, {
      initialEntries: [`/internal/runbook-sessions/${SESS_ID}`],
    });
    render(<RouterProvider router={router} />);

    await waitFor(() => {
      expect(screen.getByText('Gateway Recovery Checklist')).toBeInTheDocument();
    });
    // Only 1 Skip button rendered (for the optional step, not the mandatory step)
    expect(screen.getAllByRole('button', { name: 'Skip Optional Step' })).toHaveLength(1);
  });

  it('renders customer Knowledge Base restricted to published customer-visible articles', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url.endsWith('/auth/me')) {
          return new Response(
            JSON.stringify({
              id: 'cust-1',
              email: 'cust@acme.test',
              display_name: 'Alice Customer',
              account_type: 'customer',
              status: 'active',
              organizations: [{ id: ORG_ID, name: 'Acme Corp', slug: 'acme-corp' }],
              global_roles: [],
              permissions: ['customer.knowledge.read'],
              support_organizations: [],
            }),
            { status: 200 },
          );
        }
        if (url.includes(`/organizations/${ORG_ID}/knowledge/articles`)) {
          return new Response(
            JSON.stringify([
              {
                id: ART_ID,
                reference: 'KB-20261205-000001',
                article_type: 'faq',
                category: 'networking',
                product_service: 'api-gateway',
                version_number: 1,
                revision_id: 'rev-1',
                title: 'Customer Gateway FAQ',
                summary: 'Public troubleshooting guide.',
                tags: ['faq'],
                published_at: '2026-12-05T10:00:00Z',
              },
            ]),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/portal/knowledge'] });
    render(<RouterProvider router={router} />);

    await waitFor(() => {
      expect(screen.getByText('Customer Gateway FAQ')).toBeInTheDocument();
    });
  });
});
