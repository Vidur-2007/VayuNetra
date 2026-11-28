// Data-origin badge (master §12.5): text + glyph, never colour alone.
import { useTranslation } from 'react-i18next';
import type { Origin } from '@/contract/types';
import { ORIGIN_GLYPH } from '@/lib/naqi/origin';
import { cn } from '@/lib/utils';

export function OriginBadge({ origin, className }: { origin: Origin; className?: string }) {
  const { t } = useTranslation();
  return (
    <span className={cn('text-text-2 inline-flex items-center gap-1 text-xs', className)} data-origin={origin}>
      <span aria-hidden>{ORIGIN_GLYPH[origin]}</span>
      {t(`origin.${origin}`)}
    </span>
  );
}
