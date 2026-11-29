// Origin + provider + age, e.g. "● Observed · openaq · 12 min ago" (master §12.10: numbers always with age).
import { useTranslation } from 'react-i18next';
import type { Provenance } from '@/contract/types';
import { ORIGIN_GLYPH } from '@/lib/naqi/origin';
import { cn } from '@/lib/utils';

function formatAge(iso?: string): string | null {
  if (!iso) return null;
  const ms = Date.now() - new Date(iso).getTime();
  if (ms < 0) return null;
  const min = Math.round(ms / 60_000);
  if (min < 1) return 'just now';
  if (min < 60) return `${min} min ago`;
  const h = Math.round(min / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.round(h / 24)} d ago`;
}

export function ProvenanceLine({ provenance, className }: { provenance: Provenance; className?: string }) {
  const { t } = useTranslation();
  const age = formatAge(provenance.observed_at ?? provenance.generated_at);
  return (
    <p className={cn('text-text-2 flex items-center gap-1.5 text-xs', className)} data-origin={provenance.origin}>
      <span aria-hidden>{ORIGIN_GLYPH[provenance.origin]}</span>
      <span>{t(`origin.${provenance.origin}`)}</span>
      <span aria-hidden>·</span>
      <span>{provenance.provider}</span>
      {age && (
        <>
          <span aria-hidden>·</span>
          <span>{age}</span>
        </>
      )}
      {provenance.stale && (
        <>
          <span aria-hidden>·</span>
          <span className="text-warning">{t('states.stale_banner')}</span>
        </>
      )}
    </p>
  );
}
