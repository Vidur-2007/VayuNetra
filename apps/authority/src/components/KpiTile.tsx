// KPI tile: label, big tabular number with unit, and age/provenance (§12.10: unit and age on every number).
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { Skeleton } from './ui/skeleton';

interface Props {
  label: string;
  value: ReactNode;
  unit?: string;
  /** Age / provenance line, e.g. a ProvenanceChip or "12 min ago". */
  meta?: ReactNode;
  loading?: boolean;
  className?: string;
}

export function KpiTile({ label, value, unit, meta, loading, className }: Props) {
  return (
    <div data-testid="kpi-tile" className={cn('bg-surface flex min-w-0 flex-col gap-1 rounded-[10px] px-4 py-3', className)}>
      <span className="text-text-2 text-[13px] leading-5">{label}</span>
      {loading ? (
        <Skeleton className="h-7 w-24" />
      ) : (
        <span className="flex min-w-0 items-baseline gap-1.5">
          <span className={cn('truncate text-[22px] leading-7 font-medium', typeof value === 'number' && 'tabular')}>{value}</span>
          {unit && <span className="text-text-2 text-[13px]">{unit}</span>}
        </span>
      )}
      {meta && <span className="text-text-2 min-w-0 text-[12px] leading-4">{meta}</span>}
    </div>
  );
}
