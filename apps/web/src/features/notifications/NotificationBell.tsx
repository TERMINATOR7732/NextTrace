import { Bell, CheckCheck, Settings } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import { formatRelativeNotificationTime } from '@/features/notifications/formatTime';
import {
  getUnreadNotificationCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationRead,
} from '@/lib/apiClient';

const POLL_INTERVAL_MS = 60_000;

export function NotificationBell() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [unreadCount, setUnreadCount] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationRead[]>([]);
  const [loadingList, setLoadingList] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const userId = user?.id ?? null;

  const refreshUnreadCount = useCallback(
    async (signal?: AbortSignal) => {
      if (!userId) {
        setUnreadCount(0);
        return;
      }
      try {
        const res = await getUnreadNotificationCount(signal);
        if (!signal?.aborted) {
          setUnreadCount(res.unread_count);
        }
      } catch {
        // Silent background count failure; inbox shows explicit error state.
      }
    },
    [userId],
  );

  // Clear state immediately on user switch / logout and fetch server unread count.
  useEffect(() => {
    setItems([]);
    setUnreadCount(0);
    setOpen(false);
    setErrorMsg(null);

    if (!userId) {
      return;
    }

    const controller = new AbortController();
    void refreshUnreadCount(controller.signal);

    const interval = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void refreshUnreadCount();
      }
    }, POLL_INTERVAL_MS);

    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [userId, refreshUnreadCount]);

  // Close dropdown on outside click or Escape.
  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  const loadDropdownItems = useCallback(async () => {
    if (!userId) return;
    setLoadingList(true);
    setErrorMsg(null);
    try {
      const res = await listNotifications({ limit: 8, offset: 0 });
      setItems(Array.isArray(res.items) ? res.items : []);
      setUnreadCount(res.unread_count);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to load notifications.');
    } finally {
      setLoadingList(false);
    }
  }, [userId]);

  if (!user) {
    return null;
  }

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      void loadDropdownItems();
    }
  };

  const handleNotificationClick = async (item: NotificationRead) => {
    if (!item.read_at) {
      try {
        const updated = await markNotificationRead(item.id);
        setItems((prev) => prev.map((n) => (n.id === item.id ? updated : n)));
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // Still allow navigation if mark-read fails transiently.
      }
    }
    setOpen(false);
    if (item.resource_path) {
      navigate(item.resource_path);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await markAllNotificationsRead();
      const nowIso = new Date().toISOString();
      setItems((prev) => prev.map((n) => (n.read_at ? n : { ...n, read_at: nowIso })));
      setUnreadCount(0);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to mark notifications as read.');
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={handleToggle}
        aria-label={
          unreadCount > 0 ? `Notifications (${unreadCount} unread)` : 'Notifications'
        }
        aria-expanded={open}
        aria-haspopup="menu"
        className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700 dark:focus-visible:ring-slate-300/30"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span
            data-testid="notification-unread-badge"
            className="absolute -right-1.5 -top-1.5 inline-flex min-w-[1.125rem] items-center justify-center rounded-full bg-rose-600 px-1 py-0.2 text-[10px] font-bold leading-4 text-white"
          >
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="region"
          aria-label="Recent notifications"
          className="absolute right-0 z-50 mt-2 w-80 max-w-[90vw] rounded-lg border border-slate-200 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-900"
        >
          <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2.5 dark:border-slate-800">
            <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
              Notifications
            </span>
            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline dark:text-blue-400"
                >
                  <CheckCheck className="h-3.5 w-3.5" />
                  Mark all read
                </button>
              )}
              <Link
                to="/notifications/preferences"
                onClick={() => setOpen(false)}
                aria-label="Notification preferences"
                className="rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              >
                <Settings className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
            {loadingList ? (
              <p className="p-4 text-center text-xs text-slate-500 dark:text-slate-400">
                Loading notifications...
              </p>
            ) : errorMsg ? (
              <div className="p-4 text-center text-xs text-rose-600 dark:text-rose-400">
                <p>{errorMsg}</p>
                <button
                  type="button"
                  onClick={() => void loadDropdownItems()}
                  className="mt-2 font-medium underline"
                >
                  Retry
                </button>
              </div>
            ) : items.length === 0 ? (
              <p className="p-4 text-center text-xs text-slate-500 dark:text-slate-400">
                You are all caught up.
              </p>
            ) : (
              items.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => void handleNotificationClick(item)}
                  className={`flex w-full flex-col gap-1 px-3 py-2.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/70 ${
                    item.read_at ? 'opacity-75' : 'bg-blue-50/40 dark:bg-blue-950/20'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-medium text-slate-900 dark:text-slate-100">
                      {!item.read_at && (
                        <span
                          aria-label="Unread"
                          className="mr-1.5 inline-block h-2 w-2 rounded-full bg-blue-600 dark:bg-blue-400"
                        />
                      )}
                      {item.title}
                    </span>
                    <time
                      dateTime={item.created_at}
                      title={new Date(item.created_at).toLocaleString()}
                      className="shrink-0 text-[10px] text-slate-500 dark:text-slate-400"
                    >
                      {formatRelativeNotificationTime(item.created_at)}
                    </time>
                  </div>
                  <p className="line-clamp-2 text-[11px] text-slate-600 dark:text-slate-400">
                    {item.safe_summary}
                  </p>
                </button>
              ))
            )}
          </div>

          <div className="border-t border-slate-200 px-3 py-2 text-center dark:border-slate-800">
            <Link
              to="/notifications"
              onClick={() => setOpen(false)}
              className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              View all notifications
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
