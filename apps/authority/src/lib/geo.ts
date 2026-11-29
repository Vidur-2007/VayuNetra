// Small geodesy helpers for map overlays (C10/C11). Display geometry only — no pollution numbers come from here.
const R = 6_371_000;
const rad = (d: number) => (d * Math.PI) / 180;
const deg = (r: number) => (r * 180) / Math.PI;

/** Point `distM` metres from [lat, lng] on bearing `brgDeg` (0 = north, clockwise). */
export function destination([lat, lng]: [number, number], brgDeg: number, distM: number): [number, number] {
  const d = distM / R;
  const b = rad(brgDeg);
  const p1 = rad(lat);
  const l1 = rad(lng);
  const p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(b));
  const l2 = l1 + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
  return [deg(p2), deg(l2)];
}

export interface Plume {
  apex: [number, number];
  /** Direction the smoke travels: meteorological wind direction + 180°. */
  towardDeg: number;
  lengthM: number;
  halfAngleDeg: number;
}

/**
 * Plume cone from the wind: longer and narrower in a steady wind, short and wide in calm air. A display
 * aid for "where the smoke goes next", not a dispersion model (HYSPLIT is future scope, master §17).
 */
export function plumeFromWind(apex: [number, number], windFromDeg: number, speedMs: number, hours = 3): Plume {
  const lengthM = Math.min(8000, Math.max(1500, speedMs * 3600 * hours * 0.5));
  const halfAngleDeg = speedMs < 1 ? 55 : speedMs < 3 ? 30 : 18;
  return { apex, towardDeg: (windFromDeg + 180) % 360, lengthM, halfAngleDeg };
}

/** Polygon ring ([lat, lng]) for a plume, optionally shortened by a factor (0–1). */
export function coneRing(p: Plume, scale = 1): [number, number][] {
  const ring: [number, number][] = [p.apex];
  for (let a = -p.halfAngleDeg; a <= p.halfAngleDeg; a += p.halfAngleDeg / 6) ring.push(destination(p.apex, p.towardDeg + a, p.lengthM * scale));
  ring.push(p.apex);
  return ring;
}

export const compass = (fromDeg: number) => ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round((((fromDeg % 360) + 360) % 360) / 45) % 8];
