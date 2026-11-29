// Every screen: loading skeleton, empty, error with retry, stale-data banner, success (master §12.8, §14).
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { CloudOff, Inbox, RotateCw } from 'lucide-react';
import { Button } from '@/design/ui/button';
import { errorMessage } from '@/lib/api/client';
import { cn } from '@/lib/utils';

export function LoadingSkeleton({ className, rows = 3 }: { className?: string; rows?: number }) {
  const { t } = useTranslation();
  return (
    <div className={cn('flex flex-col gap-3', className)} role="status" aria-label={t('states.loading')}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="bg-surface-2 h-16 animate-pulse rounded-[10px]" />
      ))}
    </div>
  );
}

export function EmptyState({ title, description, action, className }: { title?: string; description?: string; action?: ReactNode; className?: string }) {
  const { t } = useTranslation();
  return (
    <div className={cn('flex flex-col items-center gap-3 px-6 py-12 text-center', className)} role="status">
      <div className="bg-surface-2 grid size-14 place-items-center rounded-[10px]">
        <Inbox className="text-text-2 size-7" aria-hidden />
      </div>
      <div className="space-y-1">
        <p className="font-display text-base font-semibold">{title ?? t('states.empty_title')}</p>
        {description && <p className="text-text-2 mx-auto max-w-sm text-sm">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, className, compact }: { error?: unknown; onRetry?: () => void; className?: string; compact?: boolean }) {
  const { t } = useTranslation();
  return (
    <div className={cn('flex flex-col items-center gap-3 text-center', compact ? 'p-4' : 'px-6 py-12', className)} role="alert" data-testid="error-state">
      <div className="bg-danger/10 grid size-12 place-items-center rounded-[10px]">
        <CloudOff className="text-danger size-6" aria-hidden />
      </div>
      <div className="space-y-1">
        <p className="font-display font-semibold">{t('states.error_title')}</p>
        {error != null && <p className="text-text-2 mx-auto max-w-sm text-sm break-words">{errorMessage(error)}</p>}
      </div>
      {onRetry && (
        <Button variant="outline" onClick={onRetry}>
          <RotateCw className="size-4" aria-hidden />
          {t('states.retry')}
        </Button>
      )}
    </div>
  );
}

export function StaleBanner({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <p className={cn('bg-warning/10 text-warning rounded-[6px] px-3 py-1.5 text-xs font-medium', className)} role="status">
      {t('states.stale_banner')}
    </p>
  );
}
