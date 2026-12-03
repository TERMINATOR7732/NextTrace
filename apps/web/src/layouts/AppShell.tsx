import { Activity, Layers } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';

import { Badge } from '@/components/Badge';
import { appEnv } from '@/lib/env';

const NAV_ITEMS = [
  { to: '/', label: 'Foundation Overview', icon: Layers, end: true },
  { to: '/system-status', label: 'System Status', icon: Activity, end: false },
] as const;

export function AppShell() {
  return (
    <div className="flex min-h-screen bg-zinc-50 text-zinc-950">
      <aside className="flex w-64 shrink-0 flex-col border-r border-zinc-200 bg-zinc-100/70">
        <div className="flex h-12 items-center gap-2.5 border-b border-zinc-200 px-4">
          <div className="flex h-6 w-6 items-center justify-center rounded bg-zinc-900 text-xs font-semibold text-white">
            NT
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold tracking-tight text-zinc-950">
              NextTrace
            </div>
            <div className="truncate text-[11px] text-zinc-500">PSE Operations Platform</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Primary">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                  isActive
                    ? 'bg-white text-zinc-950 shadow-sm ring-1 ring-zinc-200'
                    : 'text-zinc-600 hover:bg-zinc-200/60 hover:text-zinc-950'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-zinc-200 px-4 py-3 text-[11px] text-zinc-500">
          <div className="flex items-center justify-between">
            <span>Build scope</span>
            <span className="font-mono font-medium text-zinc-700">{appEnv.milestone}</span>
          </div>
          <p className="mt-1 leading-relaxed text-zinc-500">
            Foundation shell only. Business modules begin in M01.
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center justify-between border-b border-zinc-200 bg-white px-6">
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <span className="font-medium text-zinc-900">NextTrace Workspace</span>
            <span aria-hidden="true">/</span>
            <span>Foundation Shell</span>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone="neutral">M00 · Foundation</Badge>
            <span className="font-mono text-[11px] text-zinc-500">{appEnv.mode}</span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
