// Every screen state (§12.8): loading skeleton, empty, error with retry, stale banner, success.
import type { ReactNode } from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import { AlertTriangle, Clock, Inbox, RotateCw } from 'lucide-react';
import { errorMessage } from '@/lib/api/client';
import { cn } from '@/lib/utils';
import { Button } from './ui/button';
import { Skeleton } from './ui/skeleton';

export function LoadingState({ rows = 3, className, label = 'Loading' }: { rows?: number; className?: string; label?: string }) {
  return (
    <div role="status" aria-label={label} data-testid="state-loading" className={cn('space-y-3', className)}>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className={cn('h-12', i === 0 && 'h-16')} />
      ))}
      <span className="sr-only">{label}…</span>
    </div>
  );
}

export function EmptyState({ title, body, action, className }: { title: string; body?: string; action?: ReactNode; className?: string }) {
  return (
    <div data-testid="state-empty" className={cn('flex flex-col items-start gap-2 py-10', className)}>
      <Inbox className="text-text-2 size-5" aria-hidden />
      <p className="font-medium">{title}</p>
      {body && <p className="text-text-2 max-w-prose text-[13px] leading-5">{body}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = 'Could not load this', className }: { error: unknown; onRetry?: () => void; title?: string; className?: string }) {
  return (
    <div role="alert" data-testid="state-error" className={cn('flex flex-col items-start gap-2 py-10', className)}>
      <AlertTriangle className="text-text size-5" aria-hidden />
      <p className="font-medium">{title}</p>
      <p className="text-text-2 max-w-prose text-[13px] leading-5">{errorMessage(error)}</p>
      {onRetry && (
        <Button onClick={onRetry} size="sm" variant="outline">
          <RotateCw aria-hidden />
          Retry
        </Button>
      )}
    </div>
  );
}

export function StaleBanner({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <div role="status" data-testid="state-stale" className={cn('bg-surface-2 flex items-center gap-2 rounded-[10px] px-3 py-2 text-[13px] leading-5', className)}>
      <Clock className="text-text-2 size-4 shrink-0" aria-hidden />
      <span>{children ?? 'Showing the last saved data: the live source is not answering.'}</span>
    </div>
  );
}

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  loading?: ReactNode;
  isStale?: (data: T) => boolean;
  errorTitle?: string;
}

/** Renders the right state for a query: loading → error+retry → empty → (stale banner +) success. */
export function QueryView<T>({ query, children, isEmpty, empty, loading, isStale, errorTitle }: QueryViewProps<T>) {
  if (query.isPending) return <>{loading ?? <LoadingState />}</>;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} title={errorTitle} />;
  const data = query.data as T;
  if (isEmpty?.(data)) return <>{empty ?? <EmptyState title="Nothing here yet" />}</>;
  return (
    <>
      {isStale?.(data) && <StaleBanner className="mb-3" />}
      {children(data)}
    </>
  );
}
