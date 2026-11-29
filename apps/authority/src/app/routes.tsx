// Routes (laptop 2 spec): base /authority/. Pages are lazy chunks (Leaflet, charts, PDF stay off the first load).
import { lazy, Suspense, type ReactNode } from 'react';
import { createBrowserRouter, Navigate, RouterProvider, useLocation } from 'react-router';
import { LoadingState } from '@/components/StateViews';
import { AppShell } from '@/layout/AppShell';
import { useAuth } from '@/lib/auth';
import { ErrorBoundary } from './ErrorBoundary';

const SignIn = lazy(() => import('@/pages/SignIn'));
const CityMap = lazy(() => import('@/pages/CityMap'));
const CommandCenter = lazy(() => import('@/pages/CommandCenter'));
const CommandIndex = lazy(() => import('@/pages/CommandIndex'));
const Forecast = lazy(() => import('@/pages/Forecast'));
const Mitigation = lazy(() => import('@/pages/Mitigation'));
const Incidents = lazy(() => import('@/pages/Incidents'));
const Trust = lazy(() => import('@/pages/Trust'));
const NotFound = lazy(() => import('@/pages/NotFound'));

function RequireAuthority({ children }: { children: ReactNode }) {
  const signedIn = useAuth((s) => s.signedIn);
  const location = useLocation();
  if (!signedIn) return <Navigate to="/sign-in" replace state={{ from: location.pathname + location.search }} />;
  return <>{children}</>;
}

const page = (el: ReactNode) => (
  <ErrorBoundary>
    <Suspense fallback={<LoadingState className="p-6" />}>{el}</Suspense>
  </ErrorBoundary>
);

const router = createBrowserRouter(
  [
    { path: '/sign-in', element: page(<SignIn />) },
    {
      path: '/',
      element: (
        <RequireAuthority>
          <AppShell />
        </RequireAuthority>
      ),
      children: [
        { index: true, element: page(<CityMap />) },
        { path: 'incident', element: page(<CommandIndex />) },
        { path: 'incident/:id', element: page(<CommandCenter />) },
        { path: 'forecast', element: page(<Forecast />) },
        { path: 'mitigation/:incidentId?', element: page(<Mitigation />) },
        { path: 'incidents', element: page(<Incidents />) },
        { path: 'trust', element: page(<Trust />) },
        { path: '*', element: page(<NotFound />) },
      ],
    },
  ],
  { basename: '/authority' },
);

export function AppRouter() {
  return <RouterProvider router={router} />;
}
