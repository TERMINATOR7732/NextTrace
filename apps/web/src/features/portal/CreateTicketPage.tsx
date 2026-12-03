import { useState, type FormEvent } from 'react';
import { ArrowLeft, Building2, Send } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';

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
      <div>
        <Link
          to="/portal"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Support Tickets
        </Link>

        <div className="mt-3 flex items-center gap-2 text-xs font-medium text-slate-500">
          <Building2 className="h-3.5 w-3.5" />
          <span>{activeOrganization.name}</span>
        </div>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
          Submit Support Ticket
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Provide clear reproduction details and business impact so engineering can triage your
          request.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-5 rounded-lg border border-slate-200 bg-white p-6"
      >
        {errorMessage && (
          <div
            role="alert"
            className="rounded-md border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
          >
            {errorMessage}
          </div>
        )}

        <div>
          <label htmlFor="ticket-title" className="block text-sm font-medium text-slate-700">
            Title
          </label>
          <input
            id="ticket-title"
            name="title"
            type="text"
            required
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., OIDC callback returns 502 on production tenant"
            className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
          />
        </div>

        <div>
          <label htmlFor="ticket-product" className="block text-sm font-medium text-slate-700">
            Product / Service
          </label>
          <input
            id="ticket-product"
            name="product_service"
            type="text"
            required
            maxLength={120}
            value={productService}
            onChange={(e) => setProductService(e.target.value)}
            placeholder="e.g., Identity Gateway, Billing Pipeline, Telemetry Ingest"
            className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="ticket-category" className="block text-sm font-medium text-slate-700">
              Category
            </label>
            <select
              id="ticket-category"
              name="category"
              value={category}
              onChange={(e) => setCategory(e.target.value as TicketCategory)}
              className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              {CATEGORIES.map((item) => (
                <option key={item} value={item}>
                  {TICKET_CATEGORY_LABELS[item]}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="ticket-impact" className="block text-sm font-medium text-slate-700">
              Impact
            </label>
            <select
              id="ticket-impact"
              name="impact"
              value={impact}
              onChange={(e) => setImpact(e.target.value as TicketImpact)}
              className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              {IMPACTS.map((item) => (
                <option key={item} value={item}>
                  {TICKET_IMPACT_LABELS[item]}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="ticket-description" className="block text-sm font-medium text-slate-700">
            Description
          </label>
          <textarea
            id="ticket-description"
            name="description"
            required
            rows={6}
            maxLength={10000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe observed behavior, expected outcome, timestamps, and affected environments."
            className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
          />
        </div>

        <div className="flex items-center justify-end gap-3 border-t border-slate-100 pt-4">
          <Link
            to="/portal"
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Send className="h-4 w-4" />
            {isSubmitting ? 'Submitting...' : 'Submit Ticket'}
          </button>
        </div>
      </form>
    </div>
  );
}
