import { Bell, Check, CheckCheck, ExternalLink, Settings } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import { formatRelativeNotificationTime } from '@/features/notifications/formatTime';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationRead,
} from '@/lib/apiClient';

const PAGE_SIZE = 20;

export function NotificationsInboxPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<'all' | 'unread'>('all');
  const [items, setItems] = useState<NotificationRead[]>([]);
  const [total, setTotal] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const userId = user?.id ?? null;

  const loadPage = useCallback(
    async (offset: number, append: boolean, signal?: AbortSignal) => {
      if (!userId) return;
      if (append) {
        setLoadingMore(true);
      } else {
        setLoading(true);
      }
      setErrorMsg(null);
      try {
        const res = await listNotifications(
          { unreadOnly: filter === 'unread', limit: PAGE_SIZE, offset },
          signal,
        );
        const nextItems = Array.isArray(res.items) ? res.items : [];
        setItems((prev) => (append ? [...prev, ...nextItems] : nextItems));
        setTotal(res.total);
        setUnreadCount(res.unread_count);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setErrorMsg(err instanceof Error ? err.message : 'Unable to load notifications.');
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [userId, filter],
  );

  useEffect(() => {
    setItems([]);
    const controller = new AbortController();
    void loadPage(0, false, controller.signal);
    return () => controller.abort();
  }, [loadPage]);

  const handleMarkRead = async (item: NotificationRead) => {
    if (item.read_at) return;
    try {
      const updated = await markNotificationRead(item.id);
      setItems((prev) =>
        filter === 'unread'
          ? prev.filter((n) => n.id !== item.id)
          : prev.map((n) => (n.id === item.id ? updated : n)),
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to mark notification as read.');
    }
  };

  const handleOpenResource = async (item: NotificationRead) => {
    if (!item.read_at) {
      await handleMarkRead(item);
    }
    if (item.resource_path) {
      navigate(item.resource_path);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await markAllNotificationsRead();
      const nowIso = new Date().toISOString();
      setItems((prev) =>
        filter === 'unread'
          ? []
          : prev.map((n) => (n.read_at ? n : { ...n, read_at: nowIso })),
      );
      if (filter === 'unread') {
        setTotal(0);
      }
      setUnreadCount(0);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to mark all notifications as read.');
    }
  };

  const hasMore = items.length < total;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Notifications
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            {unreadCount > 0
              ? `${unreadCount} unread notification${unreadCount === 1 ? '' : 's'}`
              : 'All notifications read'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {unreadCount > 0 && (
            <button
              type="button"
              onClick={handleMarkAllRead}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Mark all read
            </button>
          )}
          <Link
            to="/notifications/preferences"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Settings className="h-3.5 w-3.5" />
            Preferences
          </Link>
        </div>
      </div>

      <div className="flex items-center gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        <button
          type="button"
          onClick={() => setFilter('all')}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            filter === 'all'
              ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950'
              : 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800'
          }`}
        >
          All
        </button>
        <button
          type="button"
          onClick={() => setFilter('unread')}
          className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            filter === 'unread'
              ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950'
              : 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800'
          }`}
        >
          Unread ({unreadCount})
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-200"
        >
          <span>{errorMsg}</span>
          <button
            type="button"
            onClick={() => void loadPage(0, false)}
            className="font-medium underline"
          >
            Retry
          </button>
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Loading notifications...
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-10 text-center">
            <Bell className="h-8 w-8 text-slate-300 dark:text-slate-600" />
            <p className="mt-3 text-sm font-medium text-slate-900 dark:text-slate-100">
              {filter === 'unread' ? 'No unread notifications' : 'No notifications yet'}
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Important updates for your authorized scope will appear here.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {items.map((item) => (
              <li
                key={item.id}
                className={`flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between ${
                  item.read_at ? '' : 'bg-zinc-100/70 dark:bg-zinc-800/40'
                }`}
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {!item.read_at && (
                      <span
                        aria-label="Unread"
                        className="inline-block h-2 w-2 rounded-full bg-zinc-900 dark:bg-zinc-100"
                      />
                    )}
                    <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                      {item.title}
                    </span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {item.category.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-400">{item.safe_summary}</p>
                  <time
                    dateTime={item.created_at}
                    title={new Date(item.created_at).toLocaleString()}
                    className="block text-[11px] text-slate-500 dark:text-slate-400"
                  >
                    {formatRelativeNotificationTime(item.created_at)}
                  </time>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {!item.read_at && (
                    <button
                      type="button"
                      onClick={() => void handleMarkRead(item)}
                      className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                    >
                      <Check className="h-3.5 w-3.5" />
                      Mark read
                    </button>
                  )}
                  {item.resource_path && (
                    <button
                      type="button"
                      onClick={() => void handleOpenResource(item)}
                      className="inline-flex items-center gap-1 rounded bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-slate-200"
                    >
                      Open
                      <ExternalLink className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {hasMore && (
        <div className="flex justify-center">
          <button
            type="button"
            disabled={loadingMore}
            onClick={() => void loadPage(items.length, true)}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            {loadingMore ? 'Loading...' : 'Load more'}
          </button>
        </div>
      )}
    </div>
  );
}
