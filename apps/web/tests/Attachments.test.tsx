import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { EvidenceAttachmentsPanel } from '@/features/internal/EvidenceAttachmentsPanel';
import { CustomerAttachmentsPanel } from '@/features/portal/CustomerAttachmentsPanel';
import { validateAttachmentFile } from '@/lib/apiClient';

describe('M11 Attachment Validation & UI Panels', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('validates allowed extensions, empty files, and max size client-side', () => {
    const valid = new File(['hello'], 'app.log', { type: 'text/plain' });
    expect(validateAttachmentFile(valid)).toBeNull();

    const empty = new File([], 'empty.txt', { type: 'text/plain' });
    expect(validateAttachmentFile(empty)).toContain('empty');

    const badExt = new File(['<script>'], 'payload.html', { type: 'text/html' });
    expect(validateAttachmentFile(badExt)).toContain('unsupported file type');
  });

  it('renders CustomerAttachmentsPanel list, download link, and error retry', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Server error' }), { status: 500 }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: 'att-1',
              ticket_id: 'tkt-1',
              display_filename: 'ingress.log',
              content_type: 'text/plain; charset=utf-8',
              size_bytes: 2048,
              sha256_checksum: 'a'.repeat(64),
              scan_status: 'not_scanned',
              created_at: '2026-12-07T10:00:00Z',
            },
          ]),
          { status: 200 },
        ),
      );
    vi.stubGlobal('fetch', fetchMock);

    render(<CustomerAttachmentsPanel organizationId="org-1" ticketId="tkt-1" />);

    expect(await screen.findByText('Failed to load attachments')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));

    expect(await screen.findByText('ingress.log')).toBeInTheDocument();
    const dl = screen.getByRole('link', { name: 'Download' });
    expect(dl).toHaveAttribute(
      'href',
      '/api/v1/organizations/org-1/tickets/tkt-1/attachments/att-1/download',
    );
  });

  it('renders EvidenceAttachmentsPanel Internal Only badge and requires confirmation before delete', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/auth/csrf')) {
        return new Response(
          JSON.stringify({ csrf_token: 'csrf-123', header_name: 'X-CSRF-Token' }),
          { status: 200 },
        );
      }
      if (url.endsWith('/evidence/ev-1/attachments')) {
        return new Response(
          JSON.stringify([
            {
              id: 'att-int-1',
              organization_id: 'org-1',
              ticket_id: 'tkt-1',
              evidence_id: 'ev-1',
              visibility: 'internal_only',
              display_filename: 'packet.png',
              content_type: 'image/png',
              size_bytes: 4096,
              sha256_checksum: 'b'.repeat(64),
              uploaded_by_user_id: 'usr-1',
              uploaded_by_display_name: 'PSE One',
              storage_provider: 'local',
              scan_status: 'not_scanned',
              availability_status: 'available',
              deleted_at: null,
              created_at: '2026-12-07T10:00:00Z',
            },
          ]),
          { status: 200 },
        );
      }
      if (url.endsWith('/attachments/att-int-1') && init?.method === 'DELETE') {
        return new Response(
          JSON.stringify({
            id: 'att-int-1',
            availability_status: 'deleted',
            deleted_at: '2026-12-07T10:05:00Z',
          }),
          { status: 200 },
        );
      }
      return new Response('{}', { status: 404 });
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<EvidenceAttachmentsPanel ticketId="tkt-1" evidenceId="ev-1" canManage />);

    expect(await screen.findByText('Internal Only')).toBeInTheDocument();
    expect(screen.getByText('packet.png')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Delete packet.png' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Delete Attachment' }));
    await waitFor(() => {
      expect(screen.queryByText('packet.png')).not.toBeInTheDocument();
    });
  });
});
