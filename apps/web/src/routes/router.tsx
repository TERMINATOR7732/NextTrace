import { createBrowserRouter } from 'react-router-dom';

import { FoundationOverviewPage } from '@/features/foundation/FoundationOverviewPage';
import { SystemStatusPage } from '@/features/system-status/SystemStatusPage';
import { AppShell } from '@/layouts/AppShell';
import { NotFoundPage } from '@/routes/NotFoundPage';

export const appRoutes = [
  {
    path: '/',
    element: <AppShell />,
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
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },
];

export const router = createBrowserRouter(appRoutes);
