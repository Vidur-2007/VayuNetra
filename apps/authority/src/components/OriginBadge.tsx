// Data-origin badge (§12.5): text + glyph, never colour alone. Neutral colours only.
import type { Origin } from '@/contract/types';
import { cn } from '@/lib/utils';

export const ORIGIN: Record<Origin, { glyph: string; label: string }> = {
  observed: { glyph: '●', label: 'Observed' },
  modelled: { glyph: '◐', label: 'Modelled' },
  forecast: { glyph: '◔', label: 'Forecast' },
  interpolated: { glyph: '◌', label: 'Interpolated' },
  simulated: { glyph: '◇', label: 'Simulated' },
  replay: { glyph: '⟲', label: 'Replay' },
};

export function OriginBadge({ origin, simulated, className }: { origin: Origin; simulated?: boolean; className?: string }) {
  const o = ORIGIN[origin];
  return (
    <span data-testid="origin-badge" data-origin={origin} className={cn('text-text-2 inline-flex items-center gap-1 text-[12px] leading-4 whitespace-nowrap', className)}>
      <span aria-hidden className="text-text">
        {o.glyph}
      </span>
      {o.label}
      {simulated && origin !== 'simulated' && (
        <>
          <span aria-hidden>·</span>
          <span aria-hidden className="text-text">◇</span>Simulated
        </>
      )}
    </span>
  );
}
