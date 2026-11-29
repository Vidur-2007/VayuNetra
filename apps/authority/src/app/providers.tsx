// App-wide providers: QueryClient, i18n, motion preferences, toasts.
import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'motion/react';
import { I18nextProvider } from 'react-i18next';
import { Toaster } from 'sonner';
import { ApiRequestError } from '@/lib/api/client';
import { i18n } from '@/lib/i18n';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Never retry 4xx; retry network / 5xx once.
      retry: (count, error) => !(error instanceof ApiRequestError && error.status >= 400 && error.status < 500) && count < 1,
    },
    mutations: { retry: false },
  },
});

/** Phones get toasts at the bottom so they never cover a page or drawer header. */
const NARROW = typeof window !== 'undefined' && window.matchMedia('(max-width: 767px)').matches;

export function Providers({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <I18nextProvider i18n={i18n}>
          {children}
          <Toaster
            theme="dark"
            position={NARROW ? 'bottom-center' : 'top-right'}
            offset={NARROW ? { bottom: 56 } : { top: 64, right: 16 }}
            toastOptions={{
              style: { background: 'var(--surface-2)', color: 'var(--text)', border: 'none', borderRadius: 10, fontFamily: 'var(--font-body)' },
            }}
          />
        </I18nextProvider>
      </QueryClientProvider>
    </MotionConfig>
  );
}
