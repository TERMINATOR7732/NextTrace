import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, fetchHealth, fetchReadiness, loginUser } from '@/lib/apiClient';
import { appRoutes } from '@/routes/router';

describe('API Client Hardening & Theme System', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    document.documentElement.classList.remove('dark');
  });

  it('handles empty proxy 500 and malformed JSON responses cleanly in probeEndpoint', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url.endsWith('/health')) {
          return new Response('', {
            status: 500,
            headers: { 'X-Correlation-ID': 'corr-empty-500' },
          });
        }
        return new Response('<html>502 Bad Gateway</html>', {
          status: 502,
          headers: { 'X-Correlation-ID': 'corr-html-502' },
        });
      }),
    );

    const health = await fetchHealth();
    expect(health.ok).toBe(false);
    expect(health.statusCode).toBe(500);
    expect(health.correlationId).toBe('corr-empty-500');
    expect(health.errorMessage).toContain('empty response');

    const ready = await fetchReadiness();
    expect(ready.ok).toBe(false);
    expect(ready.statusCode).toBe(502);
    expect(ready.errorMessage).toContain('non-JSON');
  });

  it('captures correlation ID and rate-limit metadata on ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        return new Response(
          JSON.stringify({
            error: {
              code: 'HTTP_429',
              message: 'Too many login attempts',
              correlation_id: 'corr-rate-429',
            },
          }),
          {
            status: 429,
            headers: { 'Retry-After': '45', 'X-Correlation-ID': 'corr-rate-429' },
          },
        );
      }),
    );

    await expect(loginUser('user@example.com', 'wrong')).rejects.toMatchObject({
      name: 'ApiError',
      status: 429,
      correlationId: 'corr-rate-429',
      retryAfterSeconds: 45,
    } satisfies Partial<ApiError>);
  });

  it('toggles dark and light theme and persists preference', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ detail: 'Unauthorized' }), { status: 401 })),
    );

    const router = createMemoryRouter(appRoutes, { initialEntries: ['/login'] });
    render(<RouterProvider router={router} />);

    const toggle = await screen.findByRole('button', { name: 'Switch to dark mode' });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(document.documentElement.classList.contains('dark')).toBe(true);
    });
    expect(localStorage.getItem('nt-theme')).toBe('dark');

    const lightToggle = screen.getByRole('button', { name: 'Switch to light mode' });
    fireEvent.click(lightToggle);

    await waitFor(() => {
      expect(document.documentElement.classList.contains('dark')).toBe(false);
    });
    expect(localStorage.getItem('nt-theme')).toBe('light');
  });
});
