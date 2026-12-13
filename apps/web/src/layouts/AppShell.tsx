import {
  Activity,
  AlertTriangle,
  Bell,
  BookOpen,
  Building2,
  ClipboardList,
  Clock,
  Cpu,
  GitBranch,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PlusCircle,
  ShieldCheck,
  Sun,
  Ticket,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '@/features/auth/AuthContext';
import { NotificationBell } from '@/features/notifications/NotificationBell';
import { useTheme } from '@/features/theme/useTheme';

const navLinkBase =
  'flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-900/20 dark:focus-visible:ring-zinc-300/30';

const navItemStateClass = (isActive: boolean) =>
  isActive
    ? `${navLinkBase} bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950`
    : `${navLinkBase} text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950 dark:text-zinc-400 dark:hover:bg-zinc-800/70 dark:hover:text-zinc-100`;

const navItemClass = ({ isActive }: { isActive: boolean }) => navItemStateClass(isActive);

export function AppShell() {
  const { user, activeOrganization, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const mobileDrawerRef = useRef<HTMLElement | null>(null);
  const mobileCloseBtnRef = useRef<HTMLButtonElement | null>(null);
  const mobileOpenBtnRef = useRef<HTMLButtonElement | null>(null);
  const mainContainerRef = useRef<HTMLDivElement | null>(null);
  const wasMobileOpenRef = useRef(false);

  const activeQueueView =
    location.pathname === '/internal/tickets'
      ? new URLSearchParams(location.search).get('view')
      : null;

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    if (mainContainerRef.current) {
      mainContainerRef.current.inert = mobileNavOpen;
    }
    if (mobileNavOpen) {
      wasMobileOpenRef.current = true;
      mobileCloseBtnRef.current?.focus();
    } else if (wasMobileOpenRef.current) {
      wasMobileOpenRef.current = false;
      mobileOpenBtnRef.current?.focus();
    }
  }, [mobileNavOpen]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMobileNavOpen(false);
        return;
      }
      if (e.key === 'Tab' && mobileDrawerRef.current) {
        const focusables = mobileDrawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (!first || !last) return;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileNavOpen]);

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  const perms = user?.permissions ?? [];
  const isInternal = user?.account_type === 'internal';
  const isCustomer = user?.account_type === 'customer';
  const isPlatformAdmin = isInternal && (user?.global_roles ?? []).includes('platform_admin');

  const contextLabel = isInternal
    ? 'Internal Engineering'
    : isCustomer
      ? 'Customer Portal'
      : 'NextTrace Platform';

  const navContent = (
    <nav className="space-y-4 p-3" aria-label="Primary Navigation">
      <div className="space-y-1">
        <NavLink to="/" end className={navItemClass}>
          <LayoutDashboard className="h-4 w-4 shrink-0" />
          Platform Overview
        </NavLink>
      </div>

      {(!user || isCustomer) && (
        <div className="space-y-1">
          <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Support Portal
          </p>
          <NavLink to="/portal" end className={navItemClass}>
            <Ticket className="h-4 w-4 shrink-0" />
            Customer Portal
          </NavLink>
          {isCustomer && activeOrganization && (
            <>
              <NavLink to="/portal/tickets/new" className={navItemClass}>
                <PlusCircle className="h-4 w-4 shrink-0" />
                Create Ticket
              </NavLink>
              <NavLink to="/portal/incidents" className={navItemClass}>
                <Bell className="h-4 w-4 shrink-0" />
                Service Incidents
              </NavLink>
              <NavLink to="/portal/knowledge" className={navItemClass}>
                <BookOpen className="h-4 w-4 shrink-0" />
                Knowledge Base
              </NavLink>
            </>
          )}
        </div>
      )}

      {isInternal && perms.includes('support.tickets.read') && (
        <div className="space-y-1">
          <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Engineering Queues
          </p>
          <NavLink to="/internal" end className={navItemClass}>
            <LayoutDashboard className="h-4 w-4 shrink-0" />
            PSE Workbench
          </NavLink>
          <NavLink
            to="/internal/tickets?view=my_queue"
            className={() => navItemStateClass(activeQueueView === 'my_queue')}
          >
            <UserCheck className="h-4 w-4 shrink-0" />
            My Queue
          </NavLink>
          <NavLink
            to="/internal/tickets?view=team_queue"
            className={() => navItemStateClass(activeQueueView === 'team_queue')}
          >
            <Users className="h-4 w-4 shrink-0" />
            Team Queue
          </NavLink>
          <NavLink
            to="/internal/tickets?view=unassigned"
            className={() => navItemStateClass(activeQueueView === 'unassigned')}
          >
            <Inbox className="h-4 w-4 shrink-0" />
            Unassigned
          </NavLink>
          <NavLink
            to="/internal/tickets?view=waiting_on_customer"
            className={() => navItemStateClass(activeQueueView === 'waiting_on_customer')}
          >
            <Clock className="h-4 w-4 shrink-0" />
            Waiting on Customer
          </NavLink>
        </div>
      )}

      {isInternal &&
        (perms.includes('support.diagnostics.execute') ||
          perms.includes('platform.users.manage') ||
          perms.includes('support.sla.read') ||
          perms.includes('support.incidents.read') ||
          perms.includes('support.problems.read')) && (
          <div className="space-y-1">
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              Operations &amp; Governance
            </p>
            {(perms.includes('support.diagnostics.execute') ||
              perms.includes('platform.users.manage')) && (
              <NavLink to="/internal/agents" className={navItemClass}>
                <Cpu className="h-4 w-4 shrink-0" />
                Diagnostic Agents
              </NavLink>
            )}
            {perms.includes('support.sla.read') &&
              (perms.includes('support.tickets.read') ||
                (user?.support_organizations?.length ?? 0) > 0) && (
              <NavLink to="/internal/sla" className={navItemClass}>
                <Clock className="h-4 w-4 shrink-0" />
                SLA &amp; Escalations
              </NavLink>
            )}
            {perms.includes('support.incidents.read') && (
              <NavLink to="/internal/incidents" className={navItemClass}>
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Incidents
              </NavLink>
            )}
            {perms.includes('support.problems.read') && (
              <NavLink to="/internal/problems" className={navItemClass}>
                <GitBranch className="h-4 w-4 shrink-0" />
                Problems
              </NavLink>
            )}
          </div>
        )}

      {isInternal &&
        (perms.includes('support.knowledge.read') || perms.includes('support.runbooks.read')) && (
          <div className="space-y-1">
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              Knowledge &amp; Runbooks
            </p>
            {perms.includes('support.knowledge.read') && (
              <NavLink to="/internal/knowledge" className={navItemClass}>
                <BookOpen className="h-4 w-4 shrink-0" />
                Knowledge Base
              </NavLink>
            )}
            {perms.includes('support.runbooks.read') && (
              <NavLink to="/internal/runbooks" className={navItemClass}>
                <ClipboardList className="h-4 w-4 shrink-0" />
                Runbooks
              </NavLink>
            )}
          </div>
        )}

      {isPlatformAdmin && (
        <div className="space-y-1">
          <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Platform Administration
          </p>
          <NavLink to="/internal/admin" end className={navItemClass}>
            <ShieldCheck className="h-4 w-4 shrink-0" />
            Admin Overview
          </NavLink>
          <NavLink to="/internal/admin/organizations" className={navItemClass}>
            <Building2 className="h-4 w-4 shrink-0" />
            Organizations
          </NavLink>
          <NavLink to="/internal/admin/users" className={navItemClass}>
            <Users className="h-4 w-4 shrink-0" />
            Users
          </NavLink>
          <NavLink to="/internal/admin/support-grants" className={navItemClass}>
            <KeyRound className="h-4 w-4 shrink-0" />
            Support Grants
          </NavLink>
          <NavLink to="/internal/operations" className={navItemClass}>
            <Activity className="h-4 w-4 shrink-0" />
            Operations Health
          </NavLink>
        </div>
      )}

      <div className="space-y-1 border-t border-slate-200 pt-3 dark:border-slate-800">
        <NavLink to="/system-status" className={navItemClass}>
          <Activity className="h-4 w-4 shrink-0" />
          System Status
        </NavLink>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-slate-900 focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-white dark:focus:bg-slate-100 dark:focus:text-slate-950"
      >
        Skip to main content
      </a>
      <div className="flex min-h-screen flex-col lg:flex-row">
        {/* Desktop Sidebar */}
        {!sidebarCollapsed && (
          <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:flex lg:flex-col dark:border-slate-800 dark:bg-slate-900">
            <div className="flex h-16 items-center justify-between gap-2 border-b border-slate-200 px-4 dark:border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-md bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-950">
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <div>
                  <Link
                    to="/"
                    className="text-sm font-semibold tracking-tight text-slate-900 dark:text-white"
                  >
                    NextTrace
                  </Link>
                  <p className="text-xs text-slate-500 dark:text-slate-400">Support Operations</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSidebarCollapsed(true)}
                aria-label="Collapse sidebar"
                title="Collapse sidebar"
                className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{navContent}</div>
          </aside>
        )}

        {/* Mobile Drawer */}
        {mobileNavOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div
              className="fixed inset-0 bg-slate-950/50"
              aria-hidden="true"
              onClick={() => setMobileNavOpen(false)}
            />
            <aside
              ref={mobileDrawerRef}
              role="dialog"
              aria-modal="true"
              aria-label="Mobile navigation"
              className="relative z-10 flex w-72 max-w-[85vw] flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5 dark:border-slate-800">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-8 w-8 items-center justify-center rounded-md bg-zinc-900 text-zinc-50 dark:bg-zinc-100 dark:text-zinc-950">
                    <ShieldCheck className="h-4 w-4" />
                  </div>
                  <span className="text-sm font-semibold text-slate-900 dark:text-white">
                    NextTrace
                  </span>
                </div>
                <button
                  ref={mobileCloseBtnRef}
                  type="button"
                  aria-label="Close navigation menu"
                  onClick={() => setMobileNavOpen(false)}
                  className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">{navContent}</div>
            </aside>
          </div>
        )}

        <div
          ref={mainContainerRef}
          className="flex min-w-0 flex-1 flex-col"
          aria-hidden={mobileNavOpen ? true : undefined}
        >
          <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-2 border-b border-slate-200 bg-white/95 px-3 backdrop-blur-sm sm:gap-3 sm:px-6 dark:border-slate-800 dark:bg-slate-900/95">
            <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
              {sidebarCollapsed && (
                <button
                  type="button"
                  onClick={() => setSidebarCollapsed(false)}
                  aria-label="Expand sidebar"
                  title="Expand sidebar"
                  className="hidden items-center justify-center rounded-md border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-100 lg:inline-flex dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <PanelLeftOpen className="h-4 w-4" />
                </button>
              )}
              <button
                ref={mobileOpenBtnRef}
                type="button"
                aria-label="Open navigation menu"
                aria-expanded={mobileNavOpen}
                onClick={() => setMobileNavOpen(true)}
                className="inline-flex shrink-0 items-center justify-center rounded-md border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-100 lg:hidden dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                <Menu className="h-5 w-5" />
              </button>
              <span className="inline-flex shrink-0 items-center whitespace-nowrap rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700 sm:px-2.5 sm:text-xs dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                {contextLabel}
              </span>
              {activeOrganization && (
                <span className="hidden truncate text-xs font-medium text-slate-600 sm:inline dark:text-slate-400">
                  {activeOrganization.name}
                </span>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>

              {user ? (
                <>
                  <NotificationBell />
                  <div className="hidden text-right text-xs sm:block">
                    <div className="font-medium text-slate-900 dark:text-slate-100">
                      {user.display_name}
                    </div>
                    <div className="text-slate-500 dark:text-slate-400">{user.email}</div>
                  </div>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 sm:px-3 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                  >
                    <LogOut className="h-3.5 w-3.5 shrink-0" />
                    <span>Sign out</span>
                  </button>
                </>
              ) : (
                <Link
                  to="/login"
                  className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 sm:px-3 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                >
                  <LogIn className="h-3.5 w-3.5 shrink-0" />
                  <span>Sign in</span>
                </Link>
              )}
            </div>
          </header>

          <main id="main-content" className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}
