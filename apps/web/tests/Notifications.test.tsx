import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { NotificationBell } from '@/features/notifications/NotificationBell';
import { NotificationPreferencesPage } from '@/features/notifications/NotificationPreferencesPage';
import { NotificationsInboxPage } from '@/features/notifications/NotificationsInboxPage';

const mockUserState: {
  user: {
    id: string;
    email: string;
    display_name: string;
    account_type: 'customer' | 'internal';
    permissions: string[];
  } | null;
} = {
  user: {
    id: 'user-1',
    email: 'cust@acme.example',
    display_name: 'Customer One',
    account_type: 'customer',
    permissions: ['customer.tickets.read'],
  },
};

vi.mock('@/features/auth/AuthContext', () => ({
  useAuth: () => ({
    user: mockUserState.user,
    activeOrganization: null,
    logout: vi.fn(),
  }),
}));

describe('M12 Notification Bell, Inbox, and Preferences', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    mockUserState.user = {
      id: 'user-1',
      email: 'cust@acme.example',
      display_name: 'Customer One',
      account_type: 'customer',
      permissions: ['customer.tickets.read'],
    };
  });

  it('shows unread badge from server, opens dropdown, closes on Escape, and clears on logout', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith('/notifications/unread-count')) {
        return new Response(JSON.stringify({ unread_count: 2 }), { status: 200 });
      }
      if (url.includes('/notifications?')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'n-1',
                organization_id: 'org-1',
                audience: 'customer',
                event_type: 'ticket.reply_received',
                category: 'ticket_updates',
                channel: 'in_app',
                title: 'New reply on NT-101',
                safe_summary: 'Support posted a reply.',
                resource_type: 'ticket',
                resource_id: 'tkt-1',
                resource_path: '/portal/tickets/tkt-1',
                is_mandatory: false,
                read_at: null,
                created_at: new Date().toISOString(),
              },
            ],
            total: 1,
            unread_count: 2,
            limit: 8,
            offset: 0,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    const { rerender } = render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    const badge = await screen.findByTestId('notification-unread-badge');
    expect(badge.textContent).toBe('2');

    const bellBtn = screen.getByRole('button', { name: /Notifications \(2 unread\)/i });
    fireEvent.click(bellBtn);

    expect(await screen.findByText('New reply on NT-101')).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: 'Recent notifications' })).not.toBeInTheDocument();
    });

    // Simulate logout -> component unmounts / hides without retaining prior user's badge
    mockUserState.user = null;
    rerender(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId('notification-unread-badge')).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalled();
  });

  it('renders NotificationsInboxPage with filters, pagination, and mark-all-read', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith('/auth/csrf')) {
        return new Response(
          JSON.stringify({ csrf_token: 'csrf-123', header_name: 'X-CSRF-Token' }),
          { status: 200 },
        );
      }
      if (url.endsWith('/notifications/read-all') && init?.method === 'POST') {
        return new Response(JSON.stringify({ updated_count: 1 }), { status: 200 });
      }
      if (url.includes('/notifications?')) {
        const unreadOnly = url.includes('unread_only=true');
        const offsetZero = !url.includes('offset=1');
        return new Response(
          JSON.stringify({
            items: [
              {
                id: offsetZero ? 'n-1' : 'n-2',
                organization_id: 'org-1',
                audience: 'customer',
                event_type: 'ticket.created',
                category: 'ticket_updates',
                channel: 'in_app',
                title: offsetZero ? 'Ticket NT-101 created' : 'Ticket NT-102 created',
                safe_summary: 'Queued for triage.',
                resource_type: 'ticket',
                resource_id: 'tkt-1',
                resource_path: '/portal/tickets/tkt-1',
                is_mandatory: false,
                read_at: unreadOnly || offsetZero ? null : new Date().toISOString(),
                created_at: new Date().toISOString(),
              },
            ],
            total: 2,
            unread_count: 1,
            limit: 20,
            offset: offsetZero ? 0 : 1,
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });

    render(
      <MemoryRouter>
        <NotificationsInboxPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Ticket NT-101 created')).toBeInTheDocument();

    const loadMoreBtn = screen.getByRole('button', { name: 'Load more' });
    fireEvent.click(loadMoreBtn);
    expect(await screen.findByText('Ticket NT-102 created')).toBeInTheDocument();

    const markAllBtn = screen.getByRole('button', { name: /Mark all read/i });
    fireEvent.click(markAllBtn);
    await waitFor(() => {
      expect(screen.getByText('All notifications read')).toBeInTheDocument();
    });
  });

  it('renders NotificationPreferencesPage locking mandatory security alerts and saving changes', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith('/auth/csrf')) {
        return new Response(
          JSON.stringify({ csrf_token: 'csrf-123', header_name: 'X-CSRF-Token' }),
          { status: 200 },
        );
      }
      if (url.endsWith('/notifications/preferences')) {
        const items = [
          {
            category: 'ticket_updates',
            label: 'Ticket Updates',
            description: 'Ticket creation and replies.',
            in_app_enabled: true,
            email_enabled: false,
            non_essential_enabled: init?.method === 'PUT' ? false : true,
            is_mandatory: false,
            email_provider_configured: false,
          },
          {
            category: 'security_alerts',
            label: 'Security Alerts',
            description: 'Mandatory security notifications.',
            in_app_enabled: true,
            email_enabled: false,
            non_essential_enabled: true,
            is_mandatory: true,
            email_provider_configured: false,
          },
        ];
        return new Response(JSON.stringify({ items }), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    });

    render(
      <MemoryRouter>
        <NotificationPreferencesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Ticket Updates')).toBeInTheDocument();
    const secInApp = screen.getByLabelText('Security Alerts in-app notifications');
    expect(secInApp).toBeDisabled();

    const nonEssential = screen.getByLabelText('Ticket Updates non-essential updates');
    fireEvent.click(nonEssential);

    const saveBtn = screen.getByRole('button', { name: /Save preferences/i });
    fireEvent.click(saveBtn);

    expect(await screen.findByText('Notification preferences saved.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/notifications/preferences'),
      expect.objectContaining({ method: 'PUT' }),
    );
  });
});
