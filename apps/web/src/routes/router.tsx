import { createBrowserRouter } from 'react-router-dom';

import { AuthProvider } from '@/features/auth/AuthContext';
import { LoginPage } from '@/features/auth/LoginPage';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';
import { FoundationOverviewPage } from '@/features/foundation/FoundationOverviewPage';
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
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },
];

export const router = createBrowserRouter(appRoutes);
