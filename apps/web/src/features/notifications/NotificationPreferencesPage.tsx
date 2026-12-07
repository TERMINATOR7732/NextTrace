import { ArrowLeft, Lock, Save } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import {
  getNotificationPreferences,
  type NotificationPreferenceItem,
  updateNotificationPreferences,
} from '@/lib/apiClient';

export function NotificationPreferencesPage() {
  const [items, setItems] = useState<NotificationPreferenceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const loadPreferences = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await getNotificationPreferences(signal);
      setItems(Array.isArray(res.items) ? res.items : []);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      setErrorMsg(err instanceof Error ? err.message : 'Unable to load notification preferences.');
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadPreferences(controller.signal);
    return () => controller.abort();
  }, [loadPreferences]);

  const toggleField = (
    category: NotificationPreferenceItem['category'],
    field: 'in_app_enabled' | 'email_enabled' | 'non_essential_enabled',
  ) => {
    setSavedMsg(null);
    setItems((prev) =>
      prev.map((item) => {
        if (item.category !== category) return item;
        if (item.is_mandatory && field !== 'email_enabled') return item;
        return { ...item, [field]: !item[field] };
      }),
    );
  };

  const handleSave = async () => {
    setSaving(true);
    setErrorMsg(null);
    setSavedMsg(null);
    try {
      const res = await updateNotificationPreferences(
        items.map((item) => ({
          category: item.category,
          in_app_enabled: item.in_app_enabled,
          email_enabled: item.email_enabled,
          non_essential_enabled: item.non_essential_enabled,
        })),
      );
      setItems(res.items);
      setSavedMsg('Notification preferences saved.');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to save preferences.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to="/notifications"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Notifications
          </Link>
          <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Notification Preferences
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Configure how you receive platform updates. Mandatory security alerts remain enabled.
          </p>
        </div>

        <button
          type="button"
          disabled={loading || saving || items.length === 0}
          onClick={() => void handleSave()}
          className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-slate-200"
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? 'Saving...' : 'Save preferences'}
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200"
        >
          {errorMsg}
        </div>
      )}

      {savedMsg && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200"
        >
          {savedMsg}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Loading preferences...
          </div>
        ) : (
          <div className="divide-y divide-slate-200 dark:divide-slate-800">
            {items.map((item) => (
              <div
                key={item.category}
                className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                      {item.label}
                    </span>
                    {item.is_mandatory && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-200">
                        <Lock className="h-3 w-3" />
                        Mandatory
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-400">{item.description}</p>
                </div>

                <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700 dark:text-slate-300">
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={item.in_app_enabled}
                      disabled={item.is_mandatory}
                      onChange={() => toggleField(item.category, 'in_app_enabled')}
                      aria-label={`${item.label} in-app notifications`}
                      className="h-4 w-4 rounded border-slate-300 text-slate-900 dark:border-slate-600"
                    />
                    In-app
                  </label>

                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={item.email_enabled}
                      disabled={!item.email_provider_configured}
                      onChange={() => toggleField(item.category, 'email_enabled')}
                      aria-label={`${item.label} email notifications`}
                      className="h-4 w-4 rounded border-slate-300 text-slate-900 disabled:opacity-50 dark:border-slate-600"
                    />
                    Email{!item.email_provider_configured ? ' (disabled)' : ''}
                  </label>

                  {!item.is_mandatory && (
                    <label className="inline-flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={item.non_essential_enabled}
                        onChange={() => toggleField(item.category, 'non_essential_enabled')}
                        aria-label={`${item.label} non-essential updates`}
                        className="h-4 w-4 rounded border-slate-300 text-slate-900 dark:border-slate-600"
                      />
                      Non-essential
                    </label>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
