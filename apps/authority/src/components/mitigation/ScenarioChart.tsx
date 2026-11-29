// Scenario chart (C5): baseline forecast band vs the scenario's forecast under assumptions. When the optimiser
// runs, the scenario curve drops in over 240 ms — the screen's bright moment (§12.8).
import { useMemo } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, type TooltipContentProps } from 'recharts';
import type { ForecastPoint } from '@/contract/types';
import { fmt, fmtDateTime, fmtTime } from '@/lib/format';
import { THRESHOLD } from '@/lib/naqi';

interface Row {
  ts: number;
  base: [number, number];
  baseP50: number;
  scen?: [number, number];
  scenP50?: number;
}

function Tip({ active, payload }: TooltipContentProps<number, string>) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload as Row;
  return (
    <div className="bg-surface-2 rounded-[10px] px-3 py-2 text-[13px] leading-5">
      <p className="font-medium">{fmtDateTime(new Date(r.ts).toISOString())} IST</p>
      <p>
        Baseline <span className="tabular">{fmt(r.baseP50)}</span> µg/m³ <span className="text-text-2 tabular">({fmt(r.base[0])}–{fmt(r.base[1])})</span>
      </p>
      {r.scenP50 !== undefined && r.scen && (
        <p>
          With actions <span className="tabular">{fmt(r.scenP50)}</span> µg/m³ <span className="text-text-2 tabular">({fmt(r.scen[0])}–{fmt(r.scen[1])})</span>
        </p>
      )}
    </div>
  );
}

export function ScenarioChart({ baseline, scenario, scenarioKey }: { baseline: ForecastPoint[]; scenario?: ForecastPoint[]; scenarioKey: string }) {
  const rows: Row[] = useMemo(() => {
    const byTime = new Map(scenario?.map((p) => [p.valid_at, p]));
    return baseline.map((p) => {
      const s = byTime.get(p.valid_at);
      return { ts: Date.parse(p.valid_at), base: [p.p10, p.p90], baseP50: p.p50, scen: s ? [s.p10, s.p90] : undefined, scenP50: s?.p50 };
    });
  }, [baseline, scenario]);
  const max = Math.max(100, ...rows.map((r) => r.base[1]));
  return (
    <figure className="m-0" data-testid="scenario-chart">
      <div className="h-[240px] md:h-[280px]" role="img" aria-label="Forecast PM2.5 without actions and with the chosen actions">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 12, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis
              dataKey="ts"
              type="number"
              scale="time"
              domain={['dataMin', 'dataMax']}
              tickFormatter={(t: number) => fmtTime(new Date(t).toISOString())}
              tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }}
              tickLine={false}
              axisLine={{ stroke: 'var(--line)' }}
              minTickGap={28}
            />
            <YAxis domain={[0, Math.ceil(max / 50) * 50]} width={44} tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }} tickLine={false} axisLine={false} />
            <Tooltip content={(p) => <Tip {...(p as TooltipContentProps<number, string>)} />} cursor={{ stroke: 'var(--text-2)', strokeDasharray: '3 3' }} />
            <Area dataKey="base" stroke="none" fill="var(--text-2)" fillOpacity={0.18} isAnimationActive={false} />
            <Line dataKey="baseP50" stroke="var(--text-2)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
            {scenario && (
              <>
                <Area key={`a-${scenarioKey}`} dataKey="scen" stroke="none" fill="var(--accent)" fillOpacity={0.18} isAnimationActive animationDuration={240} animationEasing="ease-out" />
                <Line key={`l-${scenarioKey}`} dataKey="scenP50" stroke="var(--accent)" strokeWidth={2} dot={false} isAnimationActive animationDuration={240} animationEasing="ease-out" />
              </>
            )}
            <ReferenceLine y={THRESHOLD.pm25.value} stroke="var(--aqi-poor)" strokeWidth={1.5} label={{ value: 'NAQI 200', position: 'insideTopRight', fill: 'var(--text)', fontSize: 12 }} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="text-text-2 mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px]">
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="0" y1="4" x2="18" y2="4" stroke="var(--text-2)" strokeWidth="1.5" />
          </svg>
          Without actions (p50, band p10–p90)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="0" y1="4" x2="18" y2="4" stroke="var(--accent)" strokeWidth="2" />
          </svg>
          With actions, under assumptions
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="0" y1="4" x2="18" y2="4" stroke="var(--aqi-poor)" strokeWidth="1.5" />
          </svg>
          NAQI 200 line (PM2.5 90 µg/m³)
        </span>
      </figcaption>
    </figure>
  );
}
