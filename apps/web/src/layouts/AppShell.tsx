import {
  Activity,
  AlertTriangle,
  Bell,
  BookOpen,
  ClipboardList,
  Clock,
  Cpu,
  GitBranch,
  Inbox,
  LayoutDashboard,
  LogIn,
  LogOut,
  PlusCircle,
  ShieldCheck,
  Ticket,
  UserCheck,
  Users,
} from 'lucide-react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';

export function AppShell() {
  const { user, activeOrganization, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="flex min-h-screen flex-col lg:flex-row">
        <aside className="w-full border-b border-slate-200 bg-white lg:w-64 lg:shrink-0 lg:border-r lg:border-b-0">
          <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-slate-900 text-white">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <Link to="/" className="text-sm font-semibold tracking-tight text-slate-900">
                NextTrace
              </Link>
              <p className="text-xs text-slate-500">Support Operations</p>
            </div>
          </div>

          <nav className="space-y-1 p-3" aria-label="Primary Navigation">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                }`
              }
            >
              <LayoutDashboard className="h-4 w-4" />
              Foundation Overview
            </NavLink>

            {(!user || user.account_type === 'customer') && (
              <NavLink
                to="/portal"
                end
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                  }`
                }
              >
                <Ticket className="h-4 w-4" />
                Customer Portal
              </NavLink>
            )}

            {user?.account_type === 'customer' && activeOrganization && (
              <>
                <NavLink
                  to="/portal/tickets/new"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <PlusCircle className="h-4 w-4" />
                  Create Ticket
                </NavLink>
                <NavLink
                  to="/portal/incidents"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <Bell className="h-4 w-4" />
                  Service Incidents
                </NavLink>
                <NavLink
                  to="/portal/knowledge"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <BookOpen className="h-4 w-4" />
                  Knowledge Base
                </NavLink>
              </>
            )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.tickets.read') && (
                <>
                  <NavLink
                    to="/internal"
                    end
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-slate-900 text-white'
                          : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                      }`
                    }
                  >
                    <LayoutDashboard className="h-4 w-4" />
                    PSE Workbench
                  </NavLink>
                  <NavLink
                    to="/internal/tickets?view=my_queue"
                    className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                  >
                    <UserCheck className="h-4 w-4" />
                    My Queue
                  </NavLink>
                  <NavLink
                    to="/internal/tickets?view=team_queue"
                    className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                  >
                    <Users className="h-4 w-4" />
                    Team Queue
                  </NavLink>
                  <NavLink
                    to="/internal/tickets?view=unassigned"
                    className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                  >
                    <Inbox className="h-4 w-4" />
                    Unassigned
                  </NavLink>
                  <NavLink
                    to="/internal/tickets?view=waiting_on_customer"
                    className="flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-900"
                  >
                    <Clock className="h-4 w-4" />
                    Waiting on Customer
                  </NavLink>
                </>
              )}

            {user?.account_type === 'internal' &&
              ((user.permissions ?? []).includes('support.diagnostics.execute') ||
                (user.permissions ?? []).includes('platform.users.manage')) && (
                <NavLink
                  to="/internal/agents"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <Cpu className="h-4 w-4" />
                  Diagnostic Agents
                </NavLink>
              )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.sla.read') && (
                <NavLink
                  to="/internal/sla"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <Clock className="h-4 w-4" />
                  SLA &amp; Escalations
                </NavLink>
              )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.incidents.read') && (
                <NavLink
                  to="/internal/incidents"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <AlertTriangle className="h-4 w-4" />
                  Incidents
                </NavLink>
              )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.problems.read') && (
                <NavLink
                  to="/internal/problems"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <GitBranch className="h-4 w-4" />
                  Problems
                </NavLink>
              )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.knowledge.read') && (
                <NavLink
                  to="/internal/knowledge"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <BookOpen className="h-4 w-4" />
                  Knowledge Base
                </NavLink>
              )}

            {user?.account_type === 'internal' &&
              (user.permissions ?? []).includes('support.runbooks.read') && (
                <NavLink
                  to="/internal/runbooks"
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  <ClipboardList className="h-4 w-4" />
                  Runbooks
                </NavLink>
              )}

            <NavLink
              to="/system-status"
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                }`
              }
            >
              <Activity className="h-4 w-4" />
              System Status
            </NavLink>
          </nav>
        </aside>

        <div className="flex flex-1 flex-col">
          <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center rounded border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                M02 · Customer Portal
              </span>
              {activeOrganization && (
                <span className="hidden text-xs text-slate-500 sm:inline">
                  {activeOrganization.name}
                </span>
              )}
            </div>

            <div className="flex items-center gap-3">
              {user ? (
                <>
                  <div className="text-right text-xs">
                    <div className="font-medium text-slate-900">{user.display_name}</div>
                    <div className="text-slate-500">{user.email}</div>
                  </div>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign out
                  </button>
                </>
              ) : (
                <Link
                  to="/login"
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  Sign in
                </Link>
              )}
            </div>
          </header>

          <main className="mx-auto w-full max-w-6xl flex-1 p-6">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}
