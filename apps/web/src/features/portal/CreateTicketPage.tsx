import { useState, type ChangeEvent, type FormEvent } from 'react';
import { Building2, Paperclip, Send, X } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { Button, ButtonLink } from '@/components/ui/Button';
import {
  FormField,
  inputClassName,
  selectClassName,
  textareaClassName,
} from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { ErrorAlert } from '@/components/ui/StatePanel';
import { useAuth } from '@/features/auth/AuthContext';
import {
  ALLOWED_ATTACHMENT_EXTENSIONS,
  ApiError,
  createOrganizationTicket,
  formatFileSize,
  type TicketCategory,
  type TicketImpact,
  uploadCustomerTicketAttachment,
  validateAttachmentFile,
} from '@/lib/apiClient';
import { TICKET_CATEGORY_LABELS, TICKET_IMPACT_LABELS } from './ticketDisplay';

const CATEGORIES: TicketCategory[] = [
  'bug',
  'configuration',
  'performance',
  'security',
  'integration',
  'question',
];

const IMPACTS: TicketImpact[] = ['low', 'medium', 'high', 'critical'];

export function CreateTicketPage() {
  const { activeOrganization } = useAuth();
  const navigate = useNavigate();

  const [title, setTitle] = useState('');
  const [productService, setProductService] = useState('');
  const [category, setCategory] = useState<TicketCategory>('bug');
  const [impact, setImpact] = useState<TicketImpact>('medium');
  const [description, setDescription] = useState('');
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!activeOrganization) {
    return null;
  }

  const handleFilesSelected = (event: ChangeEvent<HTMLInputElement>) => {
    const incoming = Array.from(event.target.files ?? []);
    event.target.value = '';
    if (incoming.length === 0) return;

    for (const file of incoming) {
      const err = validateAttachmentFile(file);
      if (err) {
        setErrorMessage(err);
        return;
      }
    }
    setErrorMessage(null);
    setSelectedFiles((prev) => [...prev, ...incoming].slice(0, 10));
  };

  const removeFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setErrorMessage(null);

    const cleanedTitle = title.trim();
    const cleanedProduct = productService.trim();
    const cleanedDescription = description.trim();

    if (cleanedTitle.length < 3) {
      setErrorMessage('Ticket title must be at least 3 characters.');
      return;
    }
    if (cleanedProduct.length < 2) {
      setErrorMessage('Product or service name must be at least 2 characters.');
      return;
    }
    if (cleanedDescription.length < 10) {
      setErrorMessage('Description must be at least 10 characters.');
      return;
    }

    setIsSubmitting(true);
    setUploadStatus(null);
    try {
      const created = await createOrganizationTicket(activeOrganization.id, {
        title: cleanedTitle,
        product_service: cleanedProduct,
        category,
        impact,
        description: cleanedDescription,
      });

      for (let i = 0; i < selectedFiles.length; i++) {
        const file = selectedFiles[i];
        if (!file) continue;
        setUploadStatus(`Uploading ${file.name} (${i + 1}/${selectedFiles.length})...`);
        await uploadCustomerTicketAttachment(
          activeOrganization.id,
          created.id,
          file,
          (pct) => setUploadStatus(`Uploading ${file.name} (${pct}%)...`),
        );
      }

      navigate(`/portal/tickets/${created.id}`, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage('Unable to submit ticket. Please try again.');
      }
      setIsSubmitting(false);
      setUploadStatus(null);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title="Submit Support Ticket"
        description="Provide clear reproduction details and business impact so engineering can triage your request."
        breadcrumbs={[
          { label: 'Support Tickets', to: '/portal' },
          { label: 'New Ticket' },
        ]}
        meta={
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
            <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{activeOrganization.name}</span>
          </div>
        }
      />

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900"
      >
        {errorMessage && <ErrorAlert title="Submission failed" message={errorMessage} />}

        <FormField label="Title" htmlFor="ticket-title" required>
          <input
            id="ticket-title"
            name="title"
            type="text"
            required
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., OIDC callback returns 502 on production tenant"
            className={inputClassName}
          />
        </FormField>

        <FormField label="Product / Service" htmlFor="ticket-product" required>
          <input
            id="ticket-product"
            name="product_service"
            type="text"
            required
            maxLength={120}
            value={productService}
            onChange={(e) => setProductService(e.target.value)}
            placeholder="e.g., Identity Gateway, Billing Pipeline, Telemetry Ingest"
            className={inputClassName}
          />
        </FormField>

        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Category" htmlFor="ticket-category">
            <select
              id="ticket-category"
              name="category"
              value={category}
              onChange={(e) => setCategory(e.target.value as TicketCategory)}
              className={`${selectClassName} w-full py-2`}
            >
              {CATEGORIES.map((item) => (
                <option key={item} value={item}>
                  {TICKET_CATEGORY_LABELS[item]}
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Impact" htmlFor="ticket-impact">
            <select
              id="ticket-impact"
              name="impact"
              value={impact}
              onChange={(e) => setImpact(e.target.value as TicketImpact)}
              className={`${selectClassName} w-full py-2`}
            >
              {IMPACTS.map((item) => (
                <option key={item} value={item}>
                  {TICKET_IMPACT_LABELS[item]}
                </option>
              ))}
            </select>
          </FormField>
        </div>

        <FormField label="Description" htmlFor="ticket-description" required>
          <textarea
            id="ticket-description"
            name="description"
            required
            rows={6}
            maxLength={10000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe observed behavior, expected outcome, timestamps, and affected environments."
            className={textareaClassName}
          />
        </FormField>

        <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-800/40">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <label
                htmlFor="ticket-attachments"
                className="flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                Supporting Attachments (Optional)
              </label>
              <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                Allowed: {ALLOWED_ATTACHMENT_EXTENSIONS.join(', ')} · Max 10 MiB per file.
              </p>
            </div>
            <input
              id="ticket-attachments"
              type="file"
              multiple
              accept={ALLOWED_ATTACHMENT_EXTENSIONS.join(',')}
              onChange={handleFilesSelected}
              className="text-xs text-slate-600 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-50 dark:text-slate-400 dark:file:border-slate-700 dark:file:bg-slate-900 dark:file:text-slate-200"
            />
          </div>

          {selectedFiles.length > 0 && (
            <ul className="divide-y divide-slate-200 rounded border border-slate-200 bg-white text-xs dark:divide-slate-800 dark:border-slate-700 dark:bg-slate-900">
              {selectedFiles.map((file, idx) => (
                <li
                  key={`${file.name}-${idx}`}
                  className="flex items-center justify-between gap-2 px-3 py-2"
                >
                  <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                    {file.name}{' '}
                    <span className="font-normal tabular-nums text-slate-500 dark:text-slate-400">
                      ({formatFileSize(file.size)})
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => removeFile(idx)}
                    aria-label={`Remove ${file.name}`}
                    className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}

          {uploadStatus && (
            <p className="text-xs font-medium text-slate-700 dark:text-slate-300">{uploadStatus}</p>
          )}
        </div>

        <div className="flex items-center justify-end gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
          <ButtonLink to="/portal" variant="secondary" size="md">
            Cancel
          </ButtonLink>
          <Button type="submit" variant="primary" size="md" disabled={isSubmitting}>
            <Send className="h-4 w-4" aria-hidden="true" />
            {isSubmitting ? 'Submitting...' : 'Submit Ticket'}
          </Button>
        </div>
      </form>
    </div>
  );
}
