// Shared by the landing hero tiles and the "Your street" tool: demo wards, the NAQI forecast as an
// hour-of-day series, and a locale-aware hour label.
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { Forecast } from '@/contract/types';

export const PLACES: { id: string; name: string }[] = [
  { id: 'W121', name: 'Kukatpally' },
  { id: 'W107', name: 'Madhapur' },
  { id: 'W150', name: 'Secunderabad' },
  { id: 'W032', name: 'Charminar' },
  { id: 'W010', name: 'Uppal' },
  { id: 'W078', name: 'Abids' },
];

/** NAQI by hour of day (0-23) over the next 24 h of the forecast; gaps take the nearest known hour. */
export function hourlySeries(fc: Forecast | undefined): number[] | null {
  const pts = (fc?.points ?? []).filter((p) => p.horizon_h >= 0 && p.horizon_h < 24 && Number.isFinite(p.p50));
  if (!pts.length) return null;
  const byHour: (number | null)[] = Array(24).fill(null);
  for (const p of [...pts].sort((a, b) => a.horizon_h - b.horizon_h)) {
    const hr = new Date(p.valid_at).getHours();
    if (byHour[hr] === null) byHour[hr] = Math.round(p.p50);
  }
  return byHour.map((v, i) => {
    if (v !== null) return v;
    for (let d = 1; d < 24; d++) {
      const a = byHour[(i + d) % 24];
      const b = byHour[(i - d + 24) % 24];
      if (a !== null) return a;
      if (b !== null) return b;
    }
    return 0;
  });
}

export function useHourLabel() {
  const { i18n } = useTranslation();
  return useMemo(() => {
    const f = new Intl.DateTimeFormat(i18n.language, { hour: 'numeric' });
    return (h: number) => f.format(new Date(2025, 0, 1, ((h % 24) + 24) % 24));
  }, [i18n.language]);
}
