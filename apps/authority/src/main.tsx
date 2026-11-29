import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@/design/tokens.css';
import '@/lib/i18n';
import { Providers } from '@/app/providers';
import { AppRouter } from '@/app/routes';
import { RootErrorBoundary } from '@/app/ErrorBoundary';
import { nudgeRefresh } from '@/lib/api/refresh';

nudgeRefresh();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RootErrorBoundary>
      <Providers>
        <AppRouter />
      </Providers>
    </RootErrorBoundary>
  </StrictMode>,
);
