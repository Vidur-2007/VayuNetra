// Number, unit and age formatting (§12.10: numbers always with unit and age).
const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' });

/** "12 min ago", "3 h ago", "2 days ago". `now` lets replay mode pass its virtual clock. */
export function ageLabel(iso: string | undefined, now: number = Date.now()): string {
  if (!iso) return 'age unknown';
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return 'age unknown';
  const diffMin = Math.round((t - now) / 60_000);
  const abs = Math.abs(diffMin);
  if (abs < 1) return 'just now';
  if (abs < 60) return rtf.format(diffMin, 'minute');
  if (abs < 48 * 60) return rtf.format(Math.round(diffMin / 60), 'hour');
  return rtf.format(Math.round(diffMin / 1440), 'day');
}

export function ageMinutes(iso: string | undefined, now: number = Date.now()): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : Math.max(0, Math.round((now - t) / 60_000));
}

const nf0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 });

export const fmt = (n: number | undefined | null, digits: 0 | 1 = 0) =>
  n === undefined || n === null || Number.isNaN(n) ? '–' : (digits ? nf1 : nf0).format(n);

/** Evidence-style value: keeps two decimals for small numbers (a 0.78 ratio stays 0.78). */
export const fmtValue = (n: number) => (Math.abs(n) < 10 ? new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(n) : fmt(n, 1));

/** Contract units → display units (ug/m3 → µg/m³). */
export const unitLabel = (u?: string) => (u ? u.replace('ug/m3', 'µg/m³').replace(/m3\b/, 'm³') : '');

export const fmtInr = (n: number) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n);

export const fmtRange = (low: number, high: number, unit = '') =>
  `${fmt(low)}–${fmt(high)}${unit ? ` ${unit}` : ''}`;

export function fmtTime(iso: string | undefined, opts: Intl.DateTimeFormatOptions = { hour: '2-digit', minute: '2-digit' }) {
  // 24-hour clock everywhere: an instrument, not a calendar app.
  if (!iso) return '–';
  return new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hourCycle: 'h23', ...opts }).format(new Date(iso));
}

export const fmtDateTime = (iso: string | undefined) =>
  fmtTime(iso, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

export const humanize = (s: string) => s.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

const METRIC: Record<string, string> = {
  mae: 'MAE',
  rmse: 'RMSE',
  bias: 'Bias',
  p10_p90_coverage: 'p10–p90 coverage',
  coverage: 'Coverage',
  precision: 'Precision',
  recall: 'Recall',
  top1_accuracy: 'Top-1 accuracy',
  top3_accuracy: 'Top-3 accuracy',
};
export const metricLabel = (m: string) => METRIC[m] ?? humanize(m);

/** Model ids like `forecast_pm25` → "Forecast PM2.5". */
export const modelLabel = (m: string) =>
  humanize(m)
    .replace(/\bpm25\b/gi, 'PM2.5')
    .replace(/\bpm10\b/gi, 'PM10')
    .replace(/\bnaqi\b/gi, 'NAQI');
