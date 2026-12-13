import { createBrowserRouter } from 'react-router-dom';

import { AuthProvider } from '@/features/auth/AuthContext';
import { AuthenticatedRoute } from '@/features/auth/AuthenticatedRoute';
import { InternalRoute } from '@/features/auth/InternalRoute';
import { LoginPage } from '@/features/auth/LoginPage';
import { PlatformAdminRoute } from '@/features/auth/PlatformAdminRoute';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import {
  INTERNAL_AGENTS_PERMISSIONS,
  INTERNAL_INCIDENTS_PERMISSIONS,
  INTERNAL_KNOWLEDGE_PERMISSIONS,
  INTERNAL_PROBLEMS_PERMISSIONS,
  INTERNAL_RUNBOOKS_PERMISSIONS,
  INTERNAL_SLA_PERMISSIONS,
  INTERNAL_WORKBENCH_PERMISSIONS,
} from '@/features/auth/routeAccess';
import { ThemeProvider } from '@/features/theme/ThemeContext';
import { AdminOrganizationsPage } from '@/features/admin/AdminOrganizationsPage';
import { AdminOverviewPage } from '@/features/admin/AdminOverviewPage';
import { AdminSupportGrantsPage } from '@/features/admin/AdminSupportGrantsPage';
import { AdminUsersPage } from '@/features/admin/AdminUsersPage';
import { OperationsDashboardPage } from '@/features/admin/OperationsDashboardPage';
import { FoundationOverviewPage } from '@/features/foundation/FoundationOverviewPage';
import { NotificationPreferencesPage } from '@/features/notifications/NotificationPreferencesPage';
import { NotificationsInboxPage } from '@/features/notifications/NotificationsInboxPage';
import { InternalAgentsPage } from '@/features/internal/InternalAgentsPage';
import { InternalArticleDetailPage } from '@/features/internal/InternalArticleDetailPage';
import { InternalIncidentDetailPage } from '@/features/internal/InternalIncidentDetailPage';
import { InternalIncidentsPage } from '@/features/internal/InternalIncidentsPage';
import { InternalKnowledgePage } from '@/features/internal/InternalKnowledgePage';
import { InternalProblemDetailPage } from '@/features/internal/InternalProblemDetailPage';
import { InternalProblemsPage } from '@/features/internal/InternalProblemsPage';
import { InternalQueuePage } from '@/features/internal/InternalQueuePage';
import { InternalRunbookDetailPage } from '@/features/internal/InternalRunbookDetailPage';
import { InternalRunbooksPage } from '@/features/internal/InternalRunbooksPage';
import { InternalSlaAdminPage } from '@/features/internal/InternalSlaAdminPage';
import { InternalTicketWorkspacePage } from '@/features/internal/InternalTicketWorkspacePage';
import { InternalWorkbenchPage } from '@/features/internal/InternalWorkbenchPage';
import { RunbookExecutionPage } from '@/features/internal/RunbookExecutionPage';
import { CreateTicketPage } from '@/features/portal/CreateTicketPage';
import { CustomerDashboardPage } from '@/features/portal/CustomerDashboardPage';
import { CustomerIncidentsPage } from '@/features/portal/CustomerIncidentsPage';
import { CustomerKnowledgePage } from '@/features/portal/CustomerKnowledgePage';
import { TicketDetailPage } from '@/features/portal/TicketDetailPage';
import { SystemStatusPage } from '@/features/system-status/SystemStatusPage';
import { AppShell } from '@/layouts/AppShell';
import { NotFoundPage } from '@/routes/NotFoundPage';
import { RouteErrorFallback } from '@/routes/RouteErrorFallback';

export const appRoutes = [
  {
    path: '/',
    errorElement: <RouteErrorFallback />,
    element: (
      <ThemeProvider>
        <AuthProvider>
          <AppShell />
        </AuthProvider>
      </ThemeProvider>
    ),
    children: [
      {
        errorElement: <RouteErrorFallback />,
        children: [
      {
        index: true,
        element: <FoundationOverviewPage />,
      },
      {
        path: 'system-status',
        element: <SystemStatusPage />,
      },
      {
        path: 'login',
        element: <LoginPage />,
      },
      {
        element: <ProtectedRoute />,
        children: [
          {
            path: 'portal',
            element: <CustomerDashboardPage />,
          },
          {
            path: 'portal/tickets/new',
            element: <CreateTicketPage />,
          },
          {
            path: 'portal/tickets/:ticketId',
            element: <TicketDetailPage />,
          },
          {
            path: 'portal/incidents',
            element: <CustomerIncidentsPage />,
          },
          {
            path: 'portal/knowledge',
            element: <CustomerKnowledgePage />,
          },
        ],
      },
      {
        element: <AuthenticatedRoute />,
        children: [
          {
            path: 'notifications',
            element: <NotificationsInboxPage />,
          },
          {
            path: 'notifications/preferences',
            element: <NotificationPreferencesPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_WORKBENCH_PERMISSIONS}
            requiredRoleLabel="Internal Support Access Required"
          />
        ),
        children: [
          {
            path: 'internal',
            element: <InternalWorkbenchPage />,
          },
          {
            path: 'internal/tickets',
            element: <InternalQueuePage />,
          },
          {
            path: 'internal/tickets/:ticketId',
            element: <InternalTicketWorkspacePage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_AGENTS_PERMISSIONS}
            requiredRoleLabel="Diagnostic Agent Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/agents',
            element: <InternalAgentsPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_SLA_PERMISSIONS}
            requiredRoleLabel="SLA Administration Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/sla',
            element: <InternalSlaAdminPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_INCIDENTS_PERMISSIONS}
            requiredRoleLabel="Incident Access Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/incidents',
            element: <InternalIncidentsPage />,
          },
          {
            path: 'internal/incidents/:incidentId',
            element: <InternalIncidentDetailPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_PROBLEMS_PERMISSIONS}
            requiredRoleLabel="Problem Management Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/problems',
            element: <InternalProblemsPage />,
          },
          {
            path: 'internal/problems/:problemId',
            element: <InternalProblemDetailPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_KNOWLEDGE_PERMISSIONS}
            requiredRoleLabel="Knowledge Base Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/knowledge',
            element: <InternalKnowledgePage />,
          },
          {
            path: 'internal/knowledge/:articleId',
            element: <InternalArticleDetailPage />,
          },
        ],
      },
      {
        element: (
          <InternalRoute
            requiredAnyPermissions={INTERNAL_RUNBOOKS_PERMISSIONS}
            requiredRoleLabel="Runbook Permission Required"
          />
        ),
        children: [
          {
            path: 'internal/runbooks',
            element: <InternalRunbooksPage />,
          },
          {
            path: 'internal/runbooks/:runbookId',
            element: <InternalRunbookDetailPage />,
          },
          {
            path: 'internal/runbook-sessions/:sessionId',
            element: <RunbookExecutionPage />,
          },
        ],
      },
      {
        element: <PlatformAdminRoute />,
        children: [
          {
            path: 'internal/admin',
            element: <AdminOverviewPage />,
          },
          {
            path: 'internal/admin/organizations',
            element: <AdminOrganizationsPage />,
          },
          {
            path: 'internal/admin/users',
            element: <AdminUsersPage />,
          },
          {
            path: 'internal/admin/support-grants',
            element: <AdminSupportGrantsPage />,
          },
          {
            path: 'internal/operations',
            element: <OperationsDashboardPage />,
          },
        ],
      },
      {
        path: '*',
        element: <NotFoundPage />,
      },
        ],
      },
    ],
  },
];

export const router = createBrowserRouter(appRoutes);
