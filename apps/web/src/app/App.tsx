import { lazy, Suspense } from 'react';
import { BrowserRouter, Route, Routes, useLocation } from 'react-router';
import { AnimatePresence } from 'motion/react';
import { ErrorBoundary } from './ErrorBoundary';
import { NotFound } from './NotFound';
import { Providers } from './providers';
import { MockFallbackBadge } from '@/lib/api/MockFallbackBadge';
import { LoadingSkeleton } from '@/design/components/StateViews';
import { InstallBanner } from '@/design/components/InstallBanner';

const Landing = lazy(() => import('@/pages/Landing'));
const Welcome = lazy(() => import('@/pages/Welcome'));
const MyAir = lazy(() => import('@/pages/MyAir'));
const Alerts = lazy(() => import('@/pages/Alerts'));
const Report = lazy(() => import('@/pages/Report'));
const WardCard = lazy(() => import('@/pages/WardCard'));
const AuthorityPlaceholder = lazy(() => import('@/pages/AuthorityPlaceholder'));

function RouteFallback() {
  return (
    <div className="mx-auto w-full max-w-2xl p-6">
      <LoadingSkeleton />
    </div>
  );
}

function AnimatedRoutes() {
  const location = useLocation();
  // The install banner is global chrome for the citizen app, not the full-bleed landing hero or the
  // authority placeholder, so it's scoped to /app/* rather than wrapping every route.
  const isCitizenApp = location.pathname.startsWith('/app');
  return (
    <>
      {isCitizenApp && <InstallBanner />}
      <AnimatePresence mode="wait" initial={false}>
        <Routes location={location} key={location.pathname}>
          <Route path="/" element={<Landing />} />
          <Route path="/app/welcome" element={<Welcome />} />
          <Route path="/app" element={<MyAir />} />
          <Route path="/app/alerts" element={<Alerts />} />
          <Route path="/app/report" element={<Report />} />
          <Route path="/app/ward/:id" element={<WardCard />} />
          <Route path="/authority" element={<AuthorityPlaceholder />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </AnimatePresence>
    </>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <Providers>
        <BrowserRouter>
          <Suspense fallback={<RouteFallback />}>
            <AnimatedRoutes />
          </Suspense>
          <MockFallbackBadge />
        </BrowserRouter>
      </Providers>
    </ErrorBoundary>
  );
}
