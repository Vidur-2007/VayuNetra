// NAQI chip — the only pill in the system (§12.6). Colour always comes with the band name (§12.5).
import type { Naqi, NaqiBand } from '@/contract/types';
import { bandFor, bandInfo, POLLUTANT_LABEL } from '@/lib/naqi';
import { cn } from '@/lib/utils';

interface Props {
  value: number;
  band?: NaqiBand;
  /** Shows "· PM2.5" when given. */
  dominant?: Naqi['dominant'];
  /** NAQI needs ≥ 3 pollutants incl. PM (§11). */
  sufficient?: boolean;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function NaqiChip({ value, band, dominant, sufficient = true, size = 'md', className }: Props) {
  const b = band ? bandInfo(band) : bandFor(value);
  return (
    <span
      data-testid="naqi-chip"
      data-band={b.band}
      className={cn(
        'inline-flex items-baseline gap-1.5 rounded-full font-medium whitespace-nowrap',
        size === 'sm' && 'px-2 py-0.5 text-[12px] leading-4',
        size === 'md' && 'px-2.5 py-0.5 text-[13px] leading-5',
        size === 'lg' && 'px-3.5 py-1 text-[15px] leading-6',
        b.className,
        !sufficient && 'opacity-80',
        className,
      )}
      title={sufficient ? undefined : 'Fewer than 3 pollutants reported: indicative only'}
    >
      <span className="tabular font-semibold">{Math.round(value)}</span>
      <span>{b.label}</span>
      {dominant && <span className="opacity-80">· {POLLUTANT_LABEL[dominant]}</span>}
      {!sufficient && <span aria-label="indicative">*</span>}
    </span>
  );
}

/** Compact NAQI from a contract `Naqi`. */
export function NaqiFrom({ naqi, ...rest }: { naqi: Naqi } & Omit<Props, 'value' | 'band' | 'sufficient'>) {
  return <NaqiChip value={naqi.value} band={naqi.band} sufficient={naqi.sufficient} {...rest} />;
}
