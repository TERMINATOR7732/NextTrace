import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { appRoutes } from '@/routes/router';

describe('NextTrace M00 Application Shell', () => {
  it('renders the platform overview shell and active operational capabilities', () => {
    const router = createMemoryRouter(appRoutes, { initialEntries: ['/'] });
    render(<RouterProvider router={router} />);

    expect(screen.getByText('NextTrace')).toBeInTheDocument();
    expect(screen.getByText('NextTrace Support Operations Platform')).toBeInTheDocument();
    expect(screen.getByText('Platform Capabilities & Security Boundaries')).toBeInTheDocument();
    expect(
      screen.getByText('Authentication required for operational workspaces'),
    ).toBeInTheDocument();
  });

  it('renders system status view and reports API probe states honestly', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', service: 'NextTrace' }), {
          status: 200,
          headers: {
            'Content-Type': 'application/json',
            'X-Correlation-ID': 'test-corr-1234',
          },
        });
      }
      return new Response(
        JSON.stringify({
          status: 'not_ready',
          service: 'NextTrace',
          dependencies: { database: { status: 'not_configured' } },
        }),
        {
          status: 503,
          headers: {
            'Content-Type': 'application/json',
            'X-Correlation-ID': 'test-corr-5678',
          },
        },
      );
    });

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/system-status'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('ok')).toBeInTheDocument();
    expect(await screen.findByText('not_ready (db: not_configured)')).toBeInTheDocument();
    expect(screen.getByText('test-corr-1234')).toBeInTheDocument();

    fetchMock.mockRestore();
  });
});
