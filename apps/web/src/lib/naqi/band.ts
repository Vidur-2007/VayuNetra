// Indian NAQI band helper — master §11. Edges only; A's engine computes the actual sub-indices.
// C and D both carry this same band-edge table so the colour never drifts between apps.
import type { NaqiBand, Pollutant } from '@/contract/types';

export const POLLUTANT_LABEL: Record<Pollutant, string> = {
  pm25: 'PM2.5',
  pm10: 'PM10',
  no2: 'NO₂',
  so2: 'SO₂',
  co: 'CO',
  o3: 'O₃',
  nh3: 'NH₃',
};

export const NAQI_BANDS: { band: NaqiBand; low: number; high: number }[] = [
  { band: 'good', low: 0, high: 50 },
  { band: 'satisfactory', low: 51, high: 100 },
  { band: 'moderate', low: 101, high: 200 },
  { band: 'poor', low: 201, high: 300 },
  { band: 'very_poor', low: 301, high: 400 },
  { band: 'severe', low: 401, high: 500 },
];

export function bandForValue(value: number): NaqiBand {
  for (const b of NAQI_BANDS) if (value <= b.high) return b.band;
  return 'severe';
}

/** Fill/text colours — master §12.5. Used only for data (map, legend, gauges, NAQI chips, forecast bands). */
export const BAND_COLORS: Record<NaqiBand, { fill: string; text: string }> = {
  good: { fill: '#55A84F', text: '#0F1214' },
  satisfactory: { fill: '#A3C853', text: '#0F1214' },
  moderate: { fill: '#FFF833', text: '#0F1214' },
  poor: { fill: '#F29C33', text: '#0F1214' },
  very_poor: { fill: '#E93F33', text: '#FFFFFF' },
  severe: { fill: '#AF2D24', text: '#FFFFFF' },
};

/**
 * The band's own fill, darkened just enough to clear WCAG AA (>= 4.5:1) as *foreground text on a
 * light surface* — the raw `fill` values are tuned to sit behind `text` (master §12.5's "text on
 * it" column) as a filled chip background, and fail badly used as text themselves: `moderate`
 * (#FFF833) is 1.1:1 on white. Used wherever a band colours a number directly, e.g. BigNaqi.
 */
export const BAND_TEXT_ON_LIGHT: Record<NaqiBand, string> = {
  good: '#43853F',
  satisfactory: '#607A27',
  moderate: '#7A7600',
  poor: '#AA620B',
  very_poor: '#E52619',
  severe: '#AF2D24',
};

export const BAND_LABEL: Record<NaqiBand, string> = {
  good: 'Good',
  satisfactory: 'Satisfactory',
  moderate: 'Moderate',
  poor: 'Poor',
  very_poor: 'Very Poor',
  severe: 'Severe',
};

/** Approximate PM2.5-to-cigarettes rule of thumb (Berkeley Earth), labelled as such wherever shown. */
export function cigaretteEquivalent(pm25_ug_m3_24h: number): number {
  return Math.round((pm25_ug_m3_24h / 22) * 10) / 10;
}
