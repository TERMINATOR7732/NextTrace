import { useState, type FormEvent } from 'react';
import { Building2, Send } from 'lucide-react';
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
  ApiError,
  createOrganizationTicket,
  type TicketCategory,
  type TicketImpact,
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
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!activeOrganization) {
    return null;
  }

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
    try {
      const created = await createOrganizationTicket(activeOrganization.id, {
        title: cleanedTitle,
        product_service: cleanedProduct,
        category,
        impact,
        description: cleanedDescription,
      });
      navigate(`/portal/tickets/${created.id}`, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage('Unable to submit ticket. Please try again.');
      }
      setIsSubmitting(false);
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
