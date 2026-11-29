// Forecast chart (C4): p10–p90 band, p50 line, CAMS (dashed) and persistence (dotted), observed points, the
// NAQI 200 threshold and the first p50 crossing (the screen's bright moment). Below it, a thermal strip drawn
// from the forecast itself: one cell per hour in its band colour (§12.6, no decorative gradient).
import { useMemo } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from 'recharts';
import type { Forecast } from '@/contract/types';
import { fmt, fmtDateTime, fmtTime } from '@/lib/format';
import { bandForForecast, THRESHOLD } from '@/lib/naqi';

type Unit = 'naqi' | 'pm25' | 'pm10';

interface Row {
  ts: number;
  band: [number, number];
  p10: number;
  p90: number;
  p50: number;
  cams?: number;
  persistence?: number;
  observed?: number;
}

export interface Crossing {
  at: string;
  value: number;
  direction: 'up' | 'down';
}

/** First time the p50 line crosses the threshold, in either direction. */
export function findCrossing(f: Forecast, threshold: number): Crossing | null {
  const pts = f.points;
  for (let i = 1; i < pts.length; i++) {
    const was = pts[i - 1].p50 > threshold;
    const is = pts[i].p50 > threshold;
    if (was !== is) return { at: pts[i].valid_at, value: pts[i].p50, direction: is ? 'up' : 'down' };
  }
  return null;
}

export function crossingText(c: Crossing | null, startsAbove: boolean) {
  if (!c) return startsAbove ? 'Stays above the NAQI 200 line' : 'Stays below the NAQI 200 line';
  return c.direction === 'up' ? `Crosses the NAQI 200 line at ${fmtTime(c.at)} IST` : `Above the NAQI 200 line until ${fmtTime(c.at)} IST`;
}

function TooltipBody({ active, payload, unit }: TooltipContentProps<number, string> & { unit: string }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload as Row;
  const u = unit ? ` ${unit}` : '';
  return (
    <div className="bg-surface-2 text-text rounded-[10px] px-3 py-2 text-[13px] leading-5">
      <p className="font-medium">{fmtDateTime(new Date(r.ts).toISOString())} IST</p>
      <p>
        Forecast <span className="tabular">{fmt(r.p50)}</span>
        {u} <span className="text-text-2">
          (likely <span className="tabular">{fmt(r.p10)}–{fmt(r.p90)}</span>)
        </span>
      </p>
      {r.observed !== undefined && (
        <p>
          Observed <span className="tabular">{fmt(r.observed)}</span>
          {u}
        </p>
      )}
      {r.cams !== undefined && (
        <p className="text-text-2">
          CAMS <span className="tabular">{fmt(r.cams)}</span>
          {u}
        </p>
      )}
      {r.persistence !== undefined && (
        <p className="text-text-2">
          Persistence <span className="tabular">{fmt(r.persistence)}</span>
          {u}
        </p>
      )}
    </div>
  );
}

export function ForecastChart({ forecast, unit }: { forecast: Forecast; unit: Unit }) {
  const th = THRESHOLD[unit];
  const unitText = unit === 'naqi' ? '' : 'µg/m³';
  const rows: Row[] = useMemo(
    () =>
      forecast.points.map((p) => ({
        ts: Date.parse(p.valid_at),
        band: [p.p10, p.p90],
        p10: p.p10,
        p90: p.p90,
        p50: p.p50,
        cams: p.cams,
        persistence: p.persistence,
        observed: p.observed,
      })),
    [forecast],
  );
  const cross = findCrossing(forecast, th.value);
  const startsAbove = (forecast.points[0]?.p50 ?? 0) > th.value;
  const max = Math.max(th.value * 1.15, ...rows.map((r) => r.p90), ...rows.map((r) => r.cams ?? 0));
  const hasObserved = rows.some((r) => r.observed !== undefined);
  const hasCams = rows.some((r) => r.cams !== undefined);
  const hasPersistence = rows.some((r) => r.persistence !== undefined);

  return (
    <figure data-testid="forecast-chart" className="m-0">
      <div className="h-[260px] md:h-[320px]" role="img" aria-label={`Forecast from ${fmtDateTime(forecast.points[0]?.valid_at)} IST, ${forecast.points.length} hours. ${crossingText(cross, startsAbove)}.`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 16, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis
              dataKey="ts"
              type="number"
              scale="time"
              domain={['dataMin', 'dataMax']}
              tickFormatter={(t: number) => fmtTime(new Date(t).toISOString())}
              stroke="var(--text-2)"
              tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }}
              tickLine={false}
              axisLine={{ stroke: 'var(--line)' }}
              minTickGap={28}
            />
            <YAxis
              domain={[0, Math.ceil(max / 50) * 50]}
              width={44}
              stroke="var(--text-2)"
              tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }}
              tickLine={false}
              axisLine={false}
            />
            <Tooltip content={(p) => <TooltipBody {...(p as TooltipContentProps<number, string>)} unit={unitText} />} cursor={{ stroke: 'var(--text-2)', strokeDasharray: '3 3' }} />
            <Area dataKey="band" stroke="none" fill="var(--text-2)" fillOpacity={0.2} isAnimationActive={false} name="p10–p90" />
            {hasCams && <Line dataKey="cams" stroke="var(--text-2)" strokeDasharray="6 4" strokeWidth={1.5} dot={false} isAnimationActive={false} name="CAMS" />}
            {hasPersistence && <Line dataKey="persistence" stroke="var(--text-2)" strokeDasharray="1 4" strokeLinecap="round" strokeWidth={2} dot={false} isAnimationActive={false} name="Persistence" />}
            <Line dataKey="p50" stroke="var(--text)" strokeWidth={2} dot={false} isAnimationActive={false} name="Forecast" />
            {hasObserved && <Scatter dataKey="observed" fill="var(--text)" stroke="var(--bg)" isAnimationActive={false} name="Observed" />}
            <ReferenceLine y={th.value} stroke="var(--aqi-poor)" strokeWidth={1.5} label={{ value: th.label, position: 'insideTopRight', fill: 'var(--text)', fontSize: 12 }} />
            {cross && (
              <>
                <ReferenceLine x={Date.parse(cross.at)} stroke="var(--aqi-poor)" strokeDasharray="3 3" />
                <ReferenceDot
                  x={Date.parse(cross.at)}
                  y={cross.value}
                  r={6}
                  fill="var(--aqi-poor)"
                  stroke="var(--bg)"
                  strokeWidth={2}
                  label={{ value: cross.direction === 'up' ? `Crosses at ${fmtTime(cross.at)}` : `Below from ${fmtTime(cross.at)}`, position: 'right', fill: 'var(--text)', fontSize: 12, offset: 10 }}
                />
              </>
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Thermal strip: the forecast's own band per hour. */}
      <div className="mt-2 ml-11 mr-3 flex h-3 overflow-hidden rounded-[3px]" aria-hidden data-testid="band-strip">
        {rows.map((r) => (
          <span key={r.ts} className="h-full flex-1" style={{ background: bandForForecast(unit, r.p50).fill, opacity: 0.55 }} />
        ))}
      </div>

      <figcaption className="text-text-2 mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="0" y1="4" x2="18" y2="4" stroke="var(--text)" strokeWidth="2" />
          </svg>
          Forecast (p50)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden className="bg-text-2/30 inline-block h-2.5 w-[18px] rounded-[2px]" />
          Likely range (p10–p90)
        </span>
        {hasObserved && (
          <span className="inline-flex items-center gap-1.5">
            <svg width="10" height="10" aria-hidden>
              <circle cx="5" cy="5" r="4" fill="var(--text)" />
            </svg>
            Observed
          </span>
        )}
        {hasCams && (
          <span className="inline-flex items-center gap-1.5">
            <svg width="18" height="8" aria-hidden>
              <line x1="0" y1="4" x2="18" y2="4" stroke="var(--text-2)" strokeWidth="1.5" strokeDasharray="6 4" />
            </svg>
            CAMS
          </span>
        )}
        {hasPersistence && (
          <span className="inline-flex items-center gap-1.5">
            <svg width="18" height="8" aria-hidden>
              <line x1="1" y1="4" x2="18" y2="4" stroke="var(--text-2)" strokeWidth="2" strokeDasharray="1 4" strokeLinecap="round" />
            </svg>
            Persistence
          </span>
        )}
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="0" y1="4" x2="18" y2="4" stroke="var(--aqi-poor)" strokeWidth="1.5" />
          </svg>
          NAQI 200 line{unit !== 'naqi' && <span className="tabular">&nbsp;= {th.value} µg/m³</span>}
        </span>
        <span>Strip: band by hour</span>
      </figcaption>
    </figure>
  );
}
