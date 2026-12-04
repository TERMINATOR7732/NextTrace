import { createBrowserRouter } from 'react-router-dom';

import { AuthProvider } from '@/features/auth/AuthContext';
import { InternalRoute } from '@/features/auth/InternalRoute';
import { LoginPage } from '@/features/auth/LoginPage';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { FoundationOverviewPage } from '@/features/foundation/FoundationOverviewPage';
import { InternalAgentsPage } from '@/features/internal/InternalAgentsPage';
import { InternalQueuePage } from '@/features/internal/InternalQueuePage';
import { InternalSlaAdminPage } from '@/features/internal/InternalSlaAdminPage';
import { InternalTicketWorkspacePage } from '@/features/internal/InternalTicketWorkspacePage';
import { InternalWorkbenchPage } from '@/features/internal/InternalWorkbenchPage';
import { CreateTicketPage } from '@/features/portal/CreateTicketPage';
import { CustomerDashboardPage } from '@/features/portal/CustomerDashboardPage';
import { TicketDetailPage } from '@/features/portal/TicketDetailPage';
import { SystemStatusPage } from '@/features/system-status/SystemStatusPage';
import { AppShell } from '@/layouts/AppShell';
import { NotFoundPage } from '@/routes/NotFoundPage';

export const appRoutes = [
  {
    path: '/',
    element: (
      <AuthProvider>
        <AppShell />
      </AuthProvider>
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
