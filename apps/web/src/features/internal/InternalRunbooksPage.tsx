import { ClipboardList, Plus, Search } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import {
  inputClassName,
  selectClassName,
  textareaClassName,
} from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { EmptyState, ErrorAlert, LoadingState } from '@/components/ui/StatePanel';
import {
  TableContainer,
  tableBodyClassName,
  tableHeadClassName,
  tableHeaderCellClassName,
  tableRowClassName,
} from '@/components/ui/Table';
import { useAuth } from '@/features/auth/AuthContext';
import {
  createInternalRunbook,
  listInternalRunbooks,
  RunbookStepType,
  RunbookSummaryRead,
} from '@/lib/apiClient';

interface DraftStep {
  step_type: RunbookStepType;
  title: string;
  instructions: string;
  expected_result: string;
  is_mandatory: boolean;
}

export function InternalRunbooksPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canManage = (user?.permissions ?? []).includes('support.runbooks.manage');

  const [runbooks, setRunbooks] = useState<RunbookSummaryRead[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('operations');
  const [preconditions, setPreconditions] = useState('');
  const [safetyWarnings, setSafetyWarnings] = useState('');
  const [steps, setSteps] = useState<DraftStep[]>([
    {
      step_type: 'check',
      title: 'Verify service health metrics',
      instructions: 'Inspect dashboard error rate and latency before taking action.',
      expected_result: 'Baseline error rate confirmed.',
      is_mandatory: true,
    },
  ]);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const data = await listInternalRunbooks(
          query.trim() ? { q: query.trim() } : undefined,
          signal,
        );
        setRunbooks(data);
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          setError(err instanceof Error ? err.message : 'Failed to load runbooks.');
        }
      } finally {
        setLoading(false);
      }
    },
    [query],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await createInternalRunbook({
        title,
        description,
        category,
        ...(preconditions ? { preconditions } : {}),
        ...(safetyWarnings ? { safety_warnings: safetyWarnings } : {}),
        steps: steps.map((s, idx) => ({
          step_order: idx + 1,
          step_type: s.step_type,
          title: s.title,
          instructions: s.instructions,
          ...(s.expected_result ? { expected_result: s.expected_result } : {}),
          is_mandatory: s.is_mandatory,
        })),
      });
      setShowCreate(false);
      navigate(`/internal/runbooks/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create runbook.');
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operational Runbooks"
        description="Controlled, step-by-step operational procedures for authorized engineers."
        breadcrumbs={[
          { label: 'PSE Workbench', to: '/internal' },
          { label: 'Runbooks' },
        ]}
        actions={
          canManage ? (
            <Button
              variant="primary"
              size="md"
              onClick={() => setShowCreate((prev) => !prev)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Runbook
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorAlert title="Runbooks error" message={error} />}

      {showCreate && canManage && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Create Structured Runbook
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            <input
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Runbook title"
              className={inputClassName}
            />
            <input
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className={inputClassName}
            />
          </div>
          <textarea
            required
            minLength={5}
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Operational scope and purpose..."
            className={textareaClassName}
          />
          <div className="grid gap-4 md:grid-cols-2">
            <input
              value={preconditions}
              onChange={(e) => setPreconditions(e.target.value)}
              placeholder="Preconditions (optional)"
              className={inputClassName}
            />
            <input
              value={safetyWarnings}
              onChange={(e) => setSafetyWarnings(e.target.value)}
              placeholder="Safety warnings (optional)"
              className={inputClassName}
            />
          </div>
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Ordered Steps
              </h3>
              <Button
                variant="secondary"
                size="xs"
                onClick={() =>
                  setSteps((prev) => [
                    ...prev,
                    {
                      step_type: 'instruction',
                      title: '',
                      instructions: '',
                      expected_result: '',
                      is_mandatory: true,
                    },
                  ])
                }
              >
                Add Step
              </Button>
            </div>
            {steps.map((step, idx) => (
              <div
                key={idx}
                className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-slate-600 dark:text-slate-400">
                    #{idx + 1}
                  </span>
                  <select
                    value={step.step_type}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, step_type: e.target.value as RunbookStepType } : item,
                        ),
                      )
                    }
                    className={`${selectClassName} text-xs`}
                  >
                    <option value="instruction">Instruction</option>
                    <option value="check">Check</option>
                    <option value="decision">Decision</option>
                    <option value="validation">Validation</option>
                    <option value="warning">Warning</option>
                    <option value="approval_required">Approval Required</option>
                    <option value="manual_action">Manual Action</option>
                  </select>
                  <input
                    required
                    value={step.title}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, title: e.target.value } : item)),
                      )
                    }
                    placeholder="Step title"
                    className={`${inputClassName} flex-1 py-1`}
                  />
                  <label className="flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300">
                    <input
                      type="checkbox"
                      checked={step.is_mandatory}
                      onChange={(e) =>
                        setSteps((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, is_mandatory: e.target.checked } : item,
                          ),
                        )
                      }
                    />
                    Mandatory
                  </label>
                </div>
                <textarea
                  required
                  rows={2}
                  value={step.instructions}
                  onChange={(e) =>
                    setSteps((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, instructions: e.target.value } : item,
                      ),
                    )
                  }
                  placeholder="Step instructions..."
                  className={textareaClassName}
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
            <Button variant="secondary" size="sm" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm">
              Create Runbook Draft
            </Button>
          </div>
        </form>
      )}

      <div className="relative max-w-md">
        <Search
          className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400 dark:text-slate-500"
          aria-hidden="true"
        />
        <input
          aria-label="Search runbooks"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search runbooks..."
          className={`${inputClassName} py-1.5 pl-9`}
        />
      </div>

      {loading ? (
        <LoadingState label="Loading runbooks..." />
      ) : runbooks.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title="No runbooks found"
          description="Try clearing your search filter or create a new structured runbook."
        />
      ) : (
        <TableContainer>
          <table className="min-w-full text-left text-sm">
            <thead className={tableHeadClassName}>
              <tr>
                <th className={tableHeaderCellClassName}>Runbook</th>
                <th className={tableHeaderCellClassName}>Version</th>
                <th className={tableHeaderCellClassName}>Status</th>
                <th className={tableHeaderCellClassName}>Steps</th>
                <th className={tableHeaderCellClassName}>Category</th>
              </tr>
            </thead>
            <tbody className={tableBodyClassName}>
              {runbooks.map((rb) => (
                <tr key={rb.id} className={tableRowClassName}>
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/runbooks/${rb.id}`}
                      className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                    >
                      <span className="font-mono text-xs text-slate-500 dark:text-slate-400">
                        {rb.reference}
                      </span>{' '}
                      — {rb.title}
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      {rb.description}
                    </p>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700 dark:text-slate-300">
                    v{rb.latest_version_number}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase text-slate-700 dark:text-slate-300">
                    {rb.latest_status.replace(/_/g, ' ')}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700 dark:text-slate-300">
                    {rb.step_count}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600 dark:text-slate-400">
                    {rb.category}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableContainer>
      )}
    </div>
  );
}
