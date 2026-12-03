import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

const ORG_ID = '11111111-1111-1111-1111-111111111111';
const TICKET_ID = '22222222-2222-2222-2222-222222222222';

function makeCustomerUser() {
  return {
    id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    email: 'alex@acme.test',
    display_name: 'Alex Rivera',
    account_type: 'customer' as const,
    status: 'active' as const,
    organizations: [
      {
        id: ORG_ID,
        name: 'Acme Corporation',
        slug: 'acme-corp',
        role_key: 'customer_user' as const,
      },
    ],
  };
}

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
      ...headers,
    },
  });
}

describe('NextTrace M02 Customer Portal', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('redirects unauthenticated users from /portal to /login', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ detail: 'Not authenticated' }, 401));

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/portal'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByRole('heading', { name: 'Sign in to NextTrace' })).toBeInTheDocument();
  });

  it('displays 429 rate-limit feedback on login', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/me')) {
        return jsonResponse({ detail: 'Not authenticated' }, 401);
      }
      if (url.endsWith('/auth/login')) {
        return jsonResponse({ detail: 'Too many attempts' }, 429, { 'Retry-After': '60' });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/login'] });
    render(<RouterProvider router={router} />);

    fireEvent.change(await screen.findByLabelText('Work Email'), {
      target: { value: 'alex@acme.test' },
    });
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'WrongPassword!' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many sign-in attempts. Please retry in 60 seconds.',
    );
  });

  it('renders customer dashboard, filters by status, and creates a ticket with CSRF', async () => {
    const createdTicket = {
      id: TICKET_ID,
      organization_id: ORG_ID,
      reference: 'NT-ABC1234567',
      title: 'OIDC callback returns 502',
      product_service: 'Identity Gateway',
      category: 'integration',
      impact: 'high',
      status: 'new',
      description: 'Users receive 502 Bad Gateway after OIDC callback.',
      assigned_engineer_display_name: 'Priya PSE',
      resolved_at: null,
      created_at: '2026-12-03T12:00:00Z',
      updated_at: '2026-12-03T12:00:00Z',
    };

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = init?.method ?? 'GET';

      if (url.endsWith('/auth/me')) {
        return jsonResponse(makeCustomerUser());
      }
      if (url.endsWith('/auth/csrf')) {
        return jsonResponse({ csrf_token: 'csrf-test-token', header_name: 'X-CSRF-Token' });
      }
      if (url.includes(`/organizations/${ORG_ID}/tickets/${TICKET_ID}`) && method === 'GET') {
        return jsonResponse(createdTicket);
      }
      if (url.includes(`/organizations/${ORG_ID}/tickets`) && method === 'POST') {
        const headers = new Headers(init?.headers);
        expect(headers.get('X-CSRF-Token')).toBe('csrf-test-token');
        return jsonResponse(createdTicket, 201);
      }
      if (url.includes(`/organizations/${ORG_ID}/tickets`) && method === 'GET') {
        if (url.includes('status=resolved')) {
          return jsonResponse({ items: [], total: 0, limit: 10, offset: 0 });
        }
        return jsonResponse({ items: [createdTicket], total: 1, limit: 10, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/portal'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('NT-ABC1234567')).toBeInTheDocument();
    expect(screen.getByText('OIDC callback returns 502')).toBeInTheDocument();

    // Filter to resolved -> empty state
    fireEvent.change(screen.getByLabelText('Filter by status'), {
      target: { value: 'resolved' },
    });
    expect(await screen.findByText('No tickets match this status')).toBeInTheDocument();

    // Navigate to create ticket
    fireEvent.click(screen.getByRole('link', { name: 'New Ticket' }));
    expect(await screen.findByRole('heading', { name: 'Submit Support Ticket' })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Title'), {
      target: { value: 'OIDC callback returns 502' },
    });
    fireEvent.change(screen.getByLabelText('Product / Service'), {
      target: { value: 'Identity Gateway' },
    });
    fireEvent.change(screen.getByLabelText('Description'), {
      target: { value: 'Users receive 502 Bad Gateway after OIDC callback.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Ticket' }));

    await waitFor(() => {
      expect(screen.getByText('Problem Description')).toBeInTheDocument();
    });
    expect(screen.getByText('Priya PSE')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });

  it('blocks internal accounts from customer portal routes', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse({
        id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        email: 'pse@nexttrace.test',
        display_name: 'Internal PSE',
        account_type: 'internal',
        status: 'active',
        organizations: [],
      }),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/portal'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('Customer Portal Access Required')).toBeInTheDocument();
  });
});
