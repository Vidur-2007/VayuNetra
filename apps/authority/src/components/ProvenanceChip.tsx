// Provenance chip (§7.1): origin + provider + age; opens the full provenance record.
import { Popover } from 'radix-ui';
import type { Provenance } from '@/contract/types';
import { ageLabel, fmtDateTime } from '@/lib/format';
import { useAgeNow } from '@/lib/clock';
import { cn } from '@/lib/utils';
import { OriginBadge } from './OriginBadge';

export function ProvenanceChip({ p, now, className }: { p: Provenance; now?: number; className?: string }) {
  const at = p.observed_at ?? p.generated_at;
  const replayNow = useAgeNow(at, p.origin);
  now = now ?? replayNow;
  const u = p.uncertainty;
  return (
    <Popover.Root>
      <Popover.Trigger
        data-testid="provenance-chip"
        className={cn(
          'bg-surface-2 hover:bg-line inline-flex min-h-11 md:min-h-7 max-w-full flex-wrap items-center gap-x-1.5 rounded-[10px] px-2 py-1 text-left text-[12px] leading-4 transition-colors',
          className,
        )}
      >
        <OriginBadge origin={p.origin} simulated={p.is_simulated} />
        <span aria-hidden className="text-text-2">
          ·
        </span>
        <span className="text-text-2 truncate">{p.provider}</span>
        <span aria-hidden className="text-text-2">
          ·
        </span>
        <span className="text-text-2 whitespace-nowrap">{ageLabel(at, now)}</span>
        {p.stale && <span className="text-text whitespace-nowrap">· Stale</span>}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content sideOffset={6} align="start" className="bg-surface-2 text-text z-50 w-72 rounded-[18px] p-4 text-[13px] leading-5 outline-none">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            <dt className="text-text-2">Origin</dt>
            <dd>
              <OriginBadge origin={p.origin} simulated={p.is_simulated} />
            </dd>
            <dt className="text-text-2">Provider</dt>
            <dd className="break-all">{p.provider}</dd>
            {p.observed_at && (
              <>
                <dt className="text-text-2">Observed</dt>
                <dd className="tabular">{fmtDateTime(p.observed_at)} IST</dd>
              </>
            )}
            <dt className="text-text-2">Generated</dt>
            <dd className="tabular">{fmtDateTime(p.generated_at)} IST</dd>
            <dt className="text-text-2">Resolution</dt>
            <dd>{p.resolution}</dd>
            {p.averaging_period && (
              <>
                <dt className="text-text-2">Averaging</dt>
                <dd>{p.averaging_period}</dd>
              </>
            )}
            {p.quality_score !== undefined && (
              <>
                <dt className="text-text-2">Quality</dt>
                <dd className="tabular">{p.quality_score.toFixed(2)}</dd>
              </>
            )}
            {u && (
              <>
                <dt className="text-text-2">Uncertainty</dt>
                <dd>
                  {u.kind}
                  {u.low !== undefined && u.high !== undefined && <span className="tabular"> {u.low}–{u.high}</span>}
                  {u.level && ` · ${u.level}`}
                  {u.note && <span className="text-text-2 block">{u.note}</span>}
                </dd>
              </>
            )}
            {p.lineage?.length ? (
              <>
                <dt className="text-text-2">Lineage</dt>
                <dd className="text-text-2 break-all">{p.lineage.join(' → ')}</dd>
              </>
            ) : null}
          </dl>
          {p.stale && <p className="mt-3">Served from a snapshot: the live source did not answer.</p>}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
