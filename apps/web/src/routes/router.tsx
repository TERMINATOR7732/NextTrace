import { createBrowserRouter } from 'react-router-dom';

import { AuthProvider } from '@/features/auth/AuthContext';
import { InternalRoute } from '@/features/auth/InternalRoute';
import { LoginPage } from '@/features/auth/LoginPage';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { ThemeProvider } from '@/features/theme/ThemeContext';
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

export const appRoutes = [
  {
    path: '/',
    element: (
      <ThemeProvider>
        <AuthProvider>
          <AppShell />
        </AuthProvider>
      </ThemeProvider>
    ),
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
        element: <InternalRoute />,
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
          {
            path: 'internal/agents',
            element: <InternalAgentsPage />,
          },
          {
            path: 'internal/sla',
            element: <InternalSlaAdminPage />,
          },
          {
            path: 'internal/incidents',
            element: <InternalIncidentsPage />,
          },
          {
            path: 'internal/incidents/:incidentId',
            element: <InternalIncidentDetailPage />,
          },
          {
            path: 'internal/problems',
            element: <InternalProblemsPage />,
          },
          {
            path: 'internal/problems/:problemId',
            element: <InternalProblemDetailPage />,
          },
          {
            path: 'internal/knowledge',
            element: <InternalKnowledgePage />,
          },
          {
            path: 'internal/knowledge/:articleId',
            element: <InternalArticleDetailPage />,
          },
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
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },
];

export const router = createBrowserRouter(appRoutes);
