// 24h forecast strip per ward — mock, master §7.3 Forecast / ForecastPoint.
import type { Forecast, ForecastPoint, Provenance } from '@/contract/types';
import { WARDS } from './wards';
import { rng, seedFrom } from './rng';

function provenance(): Provenance {
  return {
    origin: 'forecast',
    provider: 'vayunetra-forecast@v1',
    is_simulated: false,
    generated_at: new Date().toISOString(),
    resolution: 'ward',
    averaging_period: '1h',
    uncertainty: { kind: 'interval', note: 'p10-p90' },
  };
}

export function forecastForWard(wardId: string): Forecast {
  const r = rng(seedFrom(wardId + 'fc'));
  const base = wardId === 'w-charminar' || wardId === 'w-uppal' ? 200 : wardId === 'w-abids' ? 130 : 65;
  const issued = new Date();
  const points: ForecastPoint[] = Array.from({ length: 24 }, (_, h) => {
    const valid = new Date(issued.getTime() + h * 3600_000);
    // A gentle diurnal curve (worse mornings/evenings — traffic), plus a little per-hour noise.
    const diurnal = 1 + 0.25 * Math.sin((h - 7) * (Math.PI / 12));
    const p50 = Math.max(10, Math.round(base * diurnal + (r() - 0.5) * 12));
    return {
      valid_at: valid.toISOString(),
      horizon_h: h,
      p10: Math.round(p50 * 0.78),
      p50,
      p90: Math.round(p50 * 1.28),
      cams: Math.round(p50 * (0.9 + r() * 0.2)),
      persistence: base,
    };
  });
  return {
    target: { kind: 'ward', id: wardId },
    pollutant: 'pm25',
    issued_at: issued.toISOString(),
    model_version: 'vayunetra-forecast@v1',
    points,
    drivers: [
      { feature: 'wind_speed', impact: -0.3 },
      { feature: 'boundary_layer_height', impact: -0.22 },
      { feature: 'traffic_hour', impact: 0.18 },
    ],
    provenance: provenance(),
  };
}

/** Best time outside: lowest p50 in the daylight window (06:00-18:00 local). */
export function bestTimeOutside(forecast: Forecast): ForecastPoint | null {
  const daylight = forecast.points.filter((p) => {
    const h = new Date(p.valid_at).getHours();
    return h >= 6 && h <= 18;
  });
  if (!daylight.length) return null;
  return daylight.reduce((best, p) => (p.p50 < best.p50 ? p : best), daylight[0]);
}

export const ALL_WARD_IDS = WARDS.map((w) => w.id);
