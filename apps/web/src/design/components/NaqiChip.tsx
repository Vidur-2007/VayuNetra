// The one pill shape in the system (master §12.6). AQI colour only for data, always with the band name.
import { useTranslation } from 'react-i18next';
import type { NaqiBand } from '@/contract/types';
import { BAND_COLORS } from '@/lib/naqi/band';
import { cn } from '@/lib/utils';

export function NaqiChip({ value, band, className }: { value: number; band: NaqiBand; className?: string }) {
  const { t } = useTranslation();
  const c = BAND_COLORS[band];
  return (
    <span
      className={cn('tabular inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-medium', className)}
      style={{ background: c.fill, color: c.text }}
      data-naqi-band={band}
    >
      <span className="font-mono">{value}</span>
      <span>{t(`naqi_band.${band}`)}</span>
    </span>
  );
}
