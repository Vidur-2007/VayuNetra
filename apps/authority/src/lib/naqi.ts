// Indian NAQI band helper — master §11 / §12.5. Same band edges as A's engine; display only, never computes NAQI.
import type { NaqiBand, Pollutant } from '@/contract/types';

export interface BandInfo {
  band: NaqiBand;
  label: string;
  min: number;
  max: number;
  fill: string;
  text: string;
  /** Tailwind classes for a filled chip. */
  className: string;
}

export const BANDS: readonly BandInfo[] = [
  { band: 'good', label: 'Good', min: 0, max: 50, fill: '#55A84F', text: '#0F1214', className: 'bg-aqi-good text-[#0F1214]' },
  { band: 'satisfactory', label: 'Satisfactory', min: 51, max: 100, fill: '#A3C853', text: '#0F1214', className: 'bg-aqi-satisfactory text-[#0F1214]' },
  { band: 'moderate', label: 'Moderate', min: 101, max: 200, fill: '#FFF833', text: '#0F1214', className: 'bg-aqi-moderate text-[#0F1214]' },
  { band: 'poor', label: 'Poor', min: 201, max: 300, fill: '#F29C33', text: '#0F1214', className: 'bg-aqi-poor text-[#0F1214]' },
  { band: 'very_poor', label: 'Very Poor', min: 301, max: 400, fill: '#E93F33', text: '#FFFFFF', className: 'bg-aqi-very-poor text-white' },
  { band: 'severe', label: 'Severe', min: 401, max: 500, fill: '#AF2D24', text: '#FFFFFF', className: 'bg-aqi-severe text-white' },
];

const BY_BAND = Object.fromEntries(BANDS.map((b) => [b.band, b])) as Record<NaqiBand, BandInfo>;

/** Band for an NAQI value (0–500; values above 500 are Severe). Edges: 50 | 51, 100 | 101, … */
export function bandFor(value: number): BandInfo {
  const v = Math.round(value);
  return BANDS.find((b) => v <= b.max) ?? BANDS[BANDS.length - 1];
}

export const bandInfo = (band: NaqiBand): BandInfo => BY_BAND[band];

/** Episode / advisory threshold used across the authority app (start of Poor). */
export const NAQI_ALERT_THRESHOLD = 200;

export const POLLUTANT_LABEL: Record<Pollutant, string> = {
  pm25: 'PM2.5',
  pm10: 'PM10',
  no2: 'NO₂',
  so2: 'SO₂',
  co: 'CO',
  o3: 'O₃',
  nh3: 'NH₃',
};

export const UNIT_LABEL = { 'ug/m3': 'µg/m³', 'mg/m3': 'mg/m³', ppb: 'ppb' } as const;

/**
 * Display-only band for a concentration (CPCB 24 h breakpoints), used to colour forecast bands and strips.
 * It never produces an NAQI number: values shown stay in µg/m³ (§2.1, engines compute).
 */
const CONC_EDGES: Record<'pm25' | 'pm10', number[]> = {
  pm25: [30, 60, 90, 120, 250],
  pm10: [50, 100, 250, 350, 430],
};
export function bandForConcentration(pollutant: 'pm25' | 'pm10', value: number): BandInfo {
  const i = CONC_EDGES[pollutant].findIndex((edge) => value <= edge);
  return BANDS[i < 0 ? BANDS.length - 1 : i];
}

/** The NAQI 200 alert line expressed in each forecast unit. */
export const THRESHOLD: Record<'naqi' | 'pm25' | 'pm10', { value: number; label: string; unit: string }> = {
  naqi: { value: 200, label: 'NAQI 200', unit: '' },
  pm25: { value: 90, label: 'NAQI 200', unit: 'µg/m³' },
  pm10: { value: 250, label: 'NAQI 200', unit: 'µg/m³' },
};

export const bandForForecast = (pollutant: 'naqi' | 'pm25' | 'pm10', v: number) =>
  pollutant === 'naqi' ? bandFor(v) : bandForConcentration(pollutant, v);
