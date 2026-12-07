import { Download, Lock, Paperclip, Trash2, Upload } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';

import { Button } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { ErrorAlert } from '@/components/ui/StatePanel';
import {
  ALLOWED_ATTACHMENT_EXTENSIONS,
  deleteInternalAttachment,
  formatFileSize,
  getInternalAttachmentDownloadUrl,
  type InternalAttachmentRead,
  listInternalEvidenceAttachments,
  uploadInternalEvidenceAttachment,
  validateAttachmentFile,
} from '@/lib/apiClient';

interface EvidenceAttachmentsPanelProps {
  ticketId: string;
  evidenceId: string;
  canManage: boolean;
}

export function EvidenceAttachmentsPanel({
  ticketId,
  evidenceId,
  canManage,
}: EvidenceAttachmentsPanelProps) {
  const [attachments, setAttachments] = useState<InternalAttachmentRead[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<InternalAttachmentRead | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadAttachments = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const list = await listInternalEvidenceAttachments(ticketId, evidenceId, signal);
        setAttachments(Array.isArray(list) ? list : []);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load evidence attachments.',
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [ticketId, evidenceId],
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
      setErrorMessage(validationError);
      return;
    }

    setErrorMessage(null);
    setIsUploading(true);
    setUploadProgress(0);
    try {
      const created = await uploadInternalEvidenceAttachment(
        ticketId,
        evidenceId,
        file,
        (pct) => setUploadProgress(pct),
      );
      setAttachments((prev) => [...prev, created]);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Evidence attachment upload failed.');
    } finally {
      setIsUploading(false);
      setUploadProgress(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || isDeleting) return;
    setIsDeleting(true);
    setErrorMessage(null);
    try {
      await deleteInternalAttachment(ticketId, deleteTarget.id);
      setAttachments((prev) => prev.filter((item) => item.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Failed to delete attachment.');
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-2.5 rounded-md border border-slate-200 bg-white p-3.5 dark:border-slate-700 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Paperclip className="h-3.5 w-3.5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
          <span className="text-xs font-semibold text-slate-800 dark:text-slate-200">
            Evidence Attachments ({attachments.length})
          </span>
          <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-300">
            <Lock className="h-2.5 w-2.5" aria-hidden="true" />
            Internal Only
          </span>
        </div>

        {canManage && (
          <div>
            <input
              ref={fileInputRef}
              type="file"
              aria-label="Attach internal evidence file"
              accept={ALLOWED_ATTACHMENT_EXTENSIONS.join(',')}
              onChange={(e) => void handleFileChange(e)}
              className="sr-only"
            />
            <Button
              variant="secondary"
              size="xs"
              disabled={isUploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload className="h-3 w-3" aria-hidden="true" />
              {isUploading
                ? `Uploading${uploadProgress !== null ? ` (${uploadProgress}%)` : '...'}`
                : 'Attach Evidence File'}
            </Button>
          </div>
        )}
      </div>

      {uploadProgress !== null && (
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            className="h-full rounded-full bg-slate-900 transition-all dark:bg-slate-100"
            style={{ width: `${uploadProgress}%` }}
          />
        </div>
      )}

      {errorMessage && <ErrorAlert message={errorMessage} />}

      {isLoading ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">Loading evidence files...</p>
      ) : attachments.length === 0 ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          No internal files attached to this evidence record.
        </p>
      ) : (
        <ul className="divide-y divide-slate-100 text-xs dark:divide-slate-800">
          {attachments.map((att) => (
            <li
              key={att.id}
              className="flex flex-wrap items-center justify-between gap-2 py-2"
            >
              <div className="min-w-0">
                <p className="truncate font-medium text-slate-900 dark:text-slate-100">
                  {att.display_filename}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  <span className="tabular-nums">{formatFileSize(att.size_bytes)}</span> ·{' '}
                  <span className="font-mono">{att.scan_status}</span> ·{' '}
                  <span className="font-mono">sha256:{att.sha256_checksum.slice(0, 12)}</span>
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                {att.availability_status === 'available' && (
                  <a
                    href={getInternalAttachmentDownloadUrl(ticketId, att.id)}
                    download={att.display_filename}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                  >
                    <Download className="h-3 w-3" aria-hidden="true" />
                    Download
                  </a>
                )}
                {canManage && (
                  <Button
                    variant="destructive-outline"
                    size="xs"
                    onClick={() => setDeleteTarget(att)}
                    aria-label={`Delete ${att.display_filename}`}
                  >
                    <Trash2 className="h-3 w-3" aria-hidden="true" />
                    Delete
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete Evidence Attachment"
        description={`Disable and remove "${deleteTarget?.display_filename ?? ''}" from this investigation evidence record? This action is audited and cannot be undone.`}
        confirmLabel="Delete Attachment"
        destructive
        busy={isDeleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
