// Range bar for evidence-weighted contribution (§2.4: contributions only ever shown as a range).
import { cn } from '@/lib/utils';

interface Props {
  low: number;
  high: number;
  /** Scale maximum (contribution % → 100). */
  max?: number;
  unit?: string;
  /** Only the leading hypothesis is coloured (Von Restorff, §12.3). */
  emphasis?: boolean;
  label?: string;
  className?: string;
}

export function RangeBar({ low, high, max = 100, unit = '%', emphasis, label, className }: Props) {
  const l = Math.max(0, Math.min(max, low));
  const h = Math.max(l, Math.min(max, high));
  const text = `${Math.round(low)}–${Math.round(high)}${unit === '%' ? ' %' : ` ${unit}`}`;
  return (
    <div className={cn('flex items-center gap-3', className)} data-testid="range-bar">
      <div
        className="bg-surface-2 relative h-2 flex-1 rounded-[3px]"
        role="img"
        aria-label={`${label ? `${label}: ` : ''}between ${Math.round(low)} and ${Math.round(high)}${unit === '%' ? ' percent' : ` ${unit}`}`}
      >
        {[25, 50, 75].map((t) => (
          <span key={t} aria-hidden className="bg-line absolute inset-y-0 w-px" style={{ left: `${(t / max) * 100}%` }} />
        ))}
        <span
          aria-hidden
          className={cn('absolute inset-y-0 rounded-[3px]', emphasis ? 'bg-accent' : 'bg-text-2')}
          style={{ left: `${(l / max) * 100}%`, width: `${Math.max(1, ((h - l) / max) * 100)}%` }}
        />
      </div>
      <span className="tabular text-text w-20 shrink-0 text-right text-[13px]">{text}</span>
    </div>
  );
}
