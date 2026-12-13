import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  FileSearch,
  Lock,
  Plus,
} from 'lucide-react';

import { formatTicketTimestamp } from '@/features/portal/ticketDisplay';
import { EvidenceAttachmentsPanel } from './EvidenceAttachmentsPanel';
import {
  ApiError,
  createTicketEvidence,
  listTicketEvidence,
  updateTicketEvidence,
  type EvidenceCategory,
  type EvidenceClassification,
  type InvestigationEvidenceRead,
} from '@/lib/apiClient';

const MAX_CONTENT_LENGTH = 16384;

const EVIDENCE_CATEGORY_LABELS: Record<EvidenceCategory, string> = {
  observation: 'Observation',
  error_message: 'Error Message',
  configuration_detail: 'Configuration Detail',
  api_summary: 'API Request/Response Summary',
  log_excerpt: 'Log Excerpt',
  reproduction_step: 'Reproduction Step',
  environment_detail: 'Environment Detail',
  external_reference: 'External Reference',
};

const CLASSIFICATION_LABELS: Record<EvidenceClassification, string> = {
  relevant: 'Relevant',
  inconclusive: 'Inconclusive',
  needs_follow_up: 'Needs Follow-up',
};

const CLASSIFICATION_STYLES: Record<EvidenceClassification, string> = {
  relevant:
    'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800/70 dark:bg-emerald-950/50 dark:text-emerald-200',
  inconclusive:
    'border-slate-300 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300',
  needs_follow_up:
    'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800/70 dark:bg-amber-950/50 dark:text-amber-200',
};

interface InvestigationEvidenceSectionProps {
  ticketId: string;
  canManage: boolean;
  onEvidenceMutated: () => void;
}

export function InvestigationEvidenceSection({
  ticketId,
  canManage,
  onEvidenceMutated,
}: InvestigationEvidenceSectionProps) {
  const [items, setItems] = useState<InvestigationEvidenceRead[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [category, setCategory] = useState<EvidenceCategory>('observation');
  const [classification, setClassification] =
    useState<EvidenceClassification>('inconclusive');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [content, setContent] = useState('');
  const [sourceReference, setSourceReference] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadEvidence = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const res = await listTicketEvidence(ticketId, { limit: 50, offset: 0 }, signal);
        setItems(res.items);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load investigation evidence.',
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [ticketId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadEvidence(controller.signal);
    return () => controller.abort();
  }, [loadEvidence]);

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setFormError(null);

    const cleanedTitle = title.trim();
    const cleanedDesc = description.trim();
    const cleanedContent = content.trim();

    if (cleanedTitle.length < 3) {
      setFormError('Evidence title must be at least 3 characters.');
      return;
    }
    if (cleanedDesc.length < 3) {
      setFormError('Evidence description must be at least 3 characters.');
      return;
    }
    if (!cleanedContent) {
      setFormError('Evidence text content must not be empty.');
      return;
    }
    if (cleanedContent.length > MAX_CONTENT_LENGTH) {
      setFormError(`Evidence content must be <= ${MAX_CONTENT_LENGTH} characters.`);
      return;
    }

    setIsSubmitting(true);
    try {
      const created = await createTicketEvidence(ticketId, {
        category,
        classification,
        title: cleanedTitle,
        description: cleanedDesc,
        content: cleanedContent,
        source_reference: sourceReference.trim() || null,
      });
      setTitle('');
      setDescription('');
      setContent('');
      setSourceReference('');
      setShowForm(false);
      setExpandedId(created.id);
      await loadEvidence();
      onEvidenceMutated();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : 'Failed to record investigation evidence.',
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleClassificationChange = async (
    evidenceId: string,
    nextClassification: EvidenceClassification,
  ) => {
    if (isSubmitting) {
      return;
    }
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      await updateTicketEvidence(ticketId, evidenceId, {
        classification: nextClassification,
      });
      await loadEvidence();
      onEvidenceMutated();
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.message : 'Failed to update evidence classification.',
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
            <FileSearch className="h-4 w-4 text-slate-500 dark:text-slate-400" />
            Investigation Evidence
          </h2>
          <p className="mt-0.5 flex items-center gap-1.5 text-xs text-amber-800 dark:text-amber-300">
            <Lock className="h-3 w-3" />
            <span>
              Internal Only — Evidence records are redacted for secrets and never exposed to
              customers.
            </span>
          </p>
        </div>

        {canManage && (
          <button
            type="button"
            onClick={() => setShowForm((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/60"
          >
            <Plus className="h-3.5 w-3.5" />
            {showForm ? 'Close Form' : 'Add Evidence'}
          </button>
        )}
      </div>

      {showForm && canManage && (
        <form
          onSubmit={handleCreate}
          noValidate
          className="mt-4 space-y-4 rounded-md border border-amber-200 bg-amber-50/40 p-4 dark:border-amber-900/60 dark:bg-amber-950/20"
        >
          {formError && (
            <div
              role="alert"
              className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
            >
              {formError}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="evidence-category"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Evidence Category
              </label>
              <select
                id="evidence-category"
                value={category}
                onChange={(e) => setCategory(e.target.value as EvidenceCategory)}
                className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-sm text-slate-900 dark:text-slate-100"
              >
                {(Object.keys(EVIDENCE_CATEGORY_LABELS) as EvidenceCategory[]).map((key) => (
                  <option key={key} value={key}>
                    {EVIDENCE_CATEGORY_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="evidence-classification"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Classification
              </label>
              <select
                id="evidence-classification"
                value={classification}
                onChange={(e) => setClassification(e.target.value as EvidenceClassification)}
                className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-sm text-slate-900 dark:text-slate-100"
              >
                {(Object.keys(CLASSIFICATION_LABELS) as EvidenceClassification[]).map((key) => (
                  <option key={key} value={key}>
                    {CLASSIFICATION_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="evidence-title" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Evidence Title
            </label>
            <input
              id="evidence-title"
              type="text"
              maxLength={200}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Upstream 502 response header correlation"
              className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
          </div>

          <div>
            <label
              htmlFor="evidence-description"
              className="block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Summary / Finding Description
            </label>
            <input
              id="evidence-description"
              type="text"
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Concise engineering observation about this evidence..."
              className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="evidence-content"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Safe Text Evidence
              </label>
              <span className="text-[11px] text-slate-500 dark:text-slate-400">
                {content.length} / {MAX_CONTENT_LENGTH} chars (secrets auto-redacted)
              </span>
            </div>
            <textarea
              id="evidence-content"
              rows={4}
              maxLength={MAX_CONTENT_LENGTH}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Paste sanitized log excerpt, config snippet, or reproduction output..."
              className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 font-mono text-xs text-slate-900 dark:text-slate-100"
            />
          </div>

          <div>
            <label
              htmlFor="evidence-source"
              className="block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Source Reference (Optional)
            </label>
            <input
              id="evidence-source"
              type="text"
              maxLength={256}
              value={sourceReference}
              onChange={(e) => setSourceReference(e.target.value)}
              placeholder="e.g., corr-id:abc123 or service:identity-gateway"
              className="mt-1 block w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-md bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-200"
            >
              {isSubmitting ? 'Saving...' : 'Save Evidence'}
            </button>
          </div>
        </form>
      )}

      {isLoading ? (
        <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">Loading investigation evidence...</p>
      ) : errorMessage ? (
        <div
          role="alert"
          className="mt-4 flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      ) : items.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
          No investigation evidence recorded yet for this ticket.
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          {items.map((item) => {
            const isExpanded = expandedId === item.id;
            return (
              <div
                key={item.id}
                className="rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:text-slate-300">
                        {EVIDENCE_CATEGORY_LABELS[item.category]}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${CLASSIFICATION_STYLES[item.classification]}`}
                      >
                        {CLASSIFICATION_LABELS[item.classification]}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-300">
                        <Lock className="h-2.5 w-2.5" />
                        Internal Only
                      </span>
                    </div>
                    <h3 className="mt-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">{item.title}</h3>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{item.description}</p>
                    <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                      Recorded by {item.created_by_display_name} ·{' '}
                      {formatTicketTimestamp(item.created_at)}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => setExpandedId(isExpanded ? null : item.id)}
                    aria-expanded={isExpanded}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/60"
                  >
                    {isExpanded ? (
                      <>
                        Hide
                        <ChevronUp className="h-3.5 w-3.5" />
                      </>
                    ) : (
                      <>
                        Inspect
                        <ChevronDown className="h-3.5 w-3.5" />
                      </>
                    )}
                  </button>
                </div>

                {isExpanded && (
                  <div className="mt-3 space-y-3 border-t border-slate-200 dark:border-slate-800 pt-3">
                    <pre className="overflow-x-auto rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 font-mono text-xs whitespace-pre-wrap text-slate-800 dark:text-slate-200">
                      {item.content}
                    </pre>
                    {item.source_reference && (
                      <p className="text-xs text-slate-600 dark:text-slate-400">
                        <span className="font-medium">Source:</span>{' '}
                        <span className="font-mono">{item.source_reference}</span>
                      </p>
                    )}
                    {canManage && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-medium text-slate-600 dark:text-slate-400">
                          Mark classification:
                        </span>
                        {(Object.keys(CLASSIFICATION_LABELS) as EvidenceClassification[]).map(
                          (cls) => (
                            <button
                              key={cls}
                              type="button"
                              disabled={isSubmitting || item.classification === cls}
                              onClick={() => void handleClassificationChange(item.id, cls)}
                              className={`rounded border px-2 py-0.5 text-xs font-medium transition-colors ${
                                item.classification === cls
                                  ? 'border-slate-900 bg-slate-900 text-white'
                                  : 'border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 dark:bg-slate-800'
                              }`}
                            >
                              {CLASSIFICATION_LABELS[cls]}
                            </button>
                          ),
                        )}
                      </div>
                    )}
                    <EvidenceAttachmentsPanel
                      ticketId={ticketId}
                      evidenceId={item.id}
                      canManage={canManage}
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
