import { ClipboardList, Plus, Search } from 'lucide-react';
import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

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
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Operational Runbooks</h1>
          <p className="mt-1 text-sm text-slate-600">
            Controlled, step-by-step operational procedures for authorized engineers.
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-4 w-4" />
            New Runbook
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {showCreate && canManage && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="text-base font-semibold text-slate-900">Create Structured Runbook</h2>
          <div className="grid gap-4 md:grid-cols-2">
            <input
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Runbook title"
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <textarea
            required
            minLength={5}
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Operational scope and purpose..."
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
          <div className="grid gap-4 md:grid-cols-2">
            <input
              value={preconditions}
              onChange={(e) => setPreconditions(e.target.value)}
              placeholder="Preconditions (optional)"
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={safetyWarnings}
              onChange={(e) => setSafetyWarnings(e.target.value)}
              placeholder="Safety warnings (optional)"
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Ordered Steps</h3>
              <button
                type="button"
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
                className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700"
              >
                Add Step
              </button>
            </div>
            {steps.map((step, idx) => (
              <div key={idx} className="space-y-2 rounded border border-slate-200 bg-slate-50 p-3">
                <div className="flex flex-wrap gap-2">
                  <span className="py-1.5 text-xs font-semibold text-slate-600">#{idx + 1}</span>
                  <select
                    value={step.step_type}
                    onChange={(e) =>
                      setSteps((prev) =>
                        prev.map((item, i) =>
                          i === idx ? { ...item, step_type: e.target.value as RunbookStepType } : item,
                        ),
                      )
                    }
                    className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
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
                    className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-sm"
                  />
                  <label className="flex items-center gap-1 text-xs text-slate-700">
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
                  className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
            >
              Create Runbook Draft
            </button>
          </div>
        </form>
      )}

      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <input
          aria-label="Search runbooks"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search runbooks..."
          className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-sm"
        />
      </div>

      {loading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading runbooks...
        </div>
      ) : runbooks.length === 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
          <ClipboardList className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-900">No runbooks found</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Runbook</th>
                <th className="px-4 py-3">Version</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Steps</th>
                <th className="px-4 py-3">Category</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {runbooks.map((rb) => (
                <tr key={rb.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <Link
                      to={`/internal/runbooks/${rb.id}`}
                      className="font-medium text-slate-900 hover:underline"
                    >
                      {rb.reference} — {rb.title}
                    </Link>
                    <p className="mt-0.5 text-xs text-slate-500">{rb.description}</p>
                  </td>
                  <td className="px-4 py-3 text-slate-700">v{rb.latest_version_number}</td>
                  <td className="px-4 py-3 uppercase text-xs font-semibold text-slate-700">
                    {rb.latest_status.replace(/_/g, ' ')}
                  </td>
                  <td className="px-4 py-3 text-slate-700">{rb.step_count}</td>
                  <td className="px-4 py-3 text-slate-600">{rb.category}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
