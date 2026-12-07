import { Download, FileText, Paperclip, Upload } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';

import { Button } from '@/components/ui/Button';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  ALLOWED_ATTACHMENT_EXTENSIONS,
  type CustomerAttachmentRead,
  formatFileSize,
  getCustomerAttachmentDownloadUrl,
  listCustomerTicketAttachments,
  uploadCustomerTicketAttachment,
  validateAttachmentFile,
} from '@/lib/apiClient';

interface CustomerAttachmentsPanelProps {
  organizationId: string;
  ticketId: string;
}

export function CustomerAttachmentsPanel({
  organizationId,
  ticketId,
}: CustomerAttachmentsPanelProps) {
  const [attachments, setAttachments] = useState<CustomerAttachmentRead[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadAttachments = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const list = await listCustomerTicketAttachments(organizationId, ticketId, signal);
        setAttachments(Array.isArray(list) ? list : []);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load ticket attachments.',
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [organizationId, ticketId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadAttachments(controller.signal);
    return () => controller.abort();
  }, [loadAttachments]);

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || isUploading) {
      return;
    }

    const validationError = validateAttachmentFile(file);
    if (validationError) {
      setUploadError(validationError);
      return;
    }

    setUploadError(null);
    setIsUploading(true);
    setUploadProgress(0);
    try {
      const created = await uploadCustomerTicketAttachment(
        organizationId,
        ticketId,
        file,
        (pct) => setUploadProgress(pct),
      );
      setAttachments((prev) => [...prev, created]);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'File upload failed.');
    } finally {
      setIsUploading(false);
      setUploadProgress(null);
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
            Attachments ({attachments.length})
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Supported: {ALLOWED_ATTACHMENT_EXTENSIONS.join(', ')} (max 10 MiB per file).
          </p>
        </div>

        <div>
          <input
            ref={fileInputRef}
            type="file"
            aria-label="Attach supporting file"
            accept={ALLOWED_ATTACHMENT_EXTENSIONS.join(',')}
            onChange={(e) => void handleFileChange(e)}
            className="sr-only"
          />
          <Button
            variant="secondary"
            size="sm"
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload className="h-3.5 w-3.5" aria-hidden="true" />
            {isUploading
              ? `Uploading${uploadProgress !== null ? ` (${uploadProgress}%)` : '...'}`
              : 'Attach File'}
          </Button>
        </div>
      </div>

      {uploadProgress !== null && (
        <div className="mt-3 space-y-1">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div
              className="h-full rounded-full bg-slate-900 transition-all dark:bg-slate-100"
              style={{ width: `${uploadProgress}%` }}
            />
          </div>
        </div>
      )}

      {uploadError && (
        <div className="mt-3">
          <ErrorAlert title="Attachment upload failed" message={uploadError} />
        </div>
      )}

      <div className="mt-4">
        {isLoading ? (
          <LoadingState label="Loading attachments..." />
        ) : errorMessage ? (
          <ErrorAlert
            title="Failed to load attachments"
            message={errorMessage}
            onRetry={() => void loadAttachments()}
          />
        ) : attachments.length === 0 ? (
          <EmptyState
            icon={Paperclip}
            title="No attachments yet"
            description="Upload logs, screenshots, JSON diagnostics, or PDFs to help engineering reproduce the issue."
          />
        ) : (
          <ul className="divide-y divide-slate-200 rounded-md border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
            {attachments.map((att) => (
              <li
                key={att.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <FileText
                    className="h-4 w-4 shrink-0 text-slate-400 dark:text-slate-500"
                    aria-hidden="true"
                  />
                  <div className="min-w-0">
                    <p className="truncate font-medium text-slate-900 dark:text-slate-100">
                      {att.display_filename}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      <span className="tabular-nums">{formatFileSize(att.size_bytes)}</span> ·{' '}
                      <span>{att.content_type}</span> ·{' '}
                      <span className="font-mono">{att.scan_status}</span>
                    </p>
                  </div>
                </div>

                <a
                  href={getCustomerAttachmentDownloadUrl(organizationId, ticketId, att.id)}
                  download={att.display_filename}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Download
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
