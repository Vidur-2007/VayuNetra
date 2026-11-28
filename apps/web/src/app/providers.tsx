import { Suspense, useEffect, useState, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { initI18n } from '@/lib/i18n';
import { useEventStream } from '@/lib/live/useEventStream';

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false } },
});

function LiveEvents() {
  useEventStream();
  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [i18nReady, setI18nReady] = useState(false);
  useEffect(() => {
    initI18n()!.then(() => setI18nReady(true));
  }, []);

  if (!i18nReady) return null;

  return (
    <QueryClientProvider client={queryClient}>
      <Suspense fallback={null}>
        <LiveEvents />
        {children}
      </Suspense>
    </QueryClientProvider>
  );
}
