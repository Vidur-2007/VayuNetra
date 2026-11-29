// Verification card (C7): difference-in-differences effect with its CI, warnings, and the treated ward's
// observed values against the control ward's counterfactual band before and after the action.
// "Verified improvement" only when the whole CI is below zero (honest wording, §2.4).
import { useMemo } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis, type TooltipContentProps } from 'recharts';
import type { Verification } from '@/contract/types';
import { ProvenanceChip } from '@/components/ProvenanceChip';
import { fmt, fmtDateTime } from '@/lib/format';

interface Row {
  ts: number;
  band: [number, number];
  p50: number;
  observed?: number;
}

function Tip({ active, payload }: TooltipContentProps<number, string>) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload as Row;
  return (
    <div className="bg-surface-2 rounded-[10px] px-3 py-2 text-[13px] leading-5">
      <p className="font-medium">{fmtDateTime(new Date(r.ts).toISOString())} IST</p>
      {r.observed !== undefined && (
        <p>
          Treated ward <span className="tabular">{fmt(r.observed)}</span> µg/m³
        </p>
      )}
      <p className="text-text-2">
        Expected without action <span className="tabular">{fmt(r.p50)}</span> ({fmt(r.band[0])}–{fmt(r.band[1])})
      </p>
    </div>
  );
}

const METHOD = { did: 'Difference-in-differences', before_after: 'Before / after', weather_normalised: 'Weather-normalised' } as const;

export function VerificationCard({ v, wardName }: { v: Verification; wardName: (id: string) => string }) {
  const verified = v.ci_high < 0;
  const worse = v.ci_low > 0;
  const rows: Row[] = useMemo(
    () => [...v.before, ...v.after].map((p) => ({ ts: Date.parse(p.valid_at), band: [p.p10, p.p90], p50: p.p50, observed: p.observed })),
    [v],
  );
  const actionAt = v.after[0] ? Date.parse(v.after[0].valid_at) : undefined;
  return (
    <section aria-labelledby="ver-title" className="bg-surface-2 rounded-[18px] p-4" data-testid="verification-card" data-verified={verified}>
      <h3 id="ver-title" className="font-display text-[20px] leading-7 font-semibold">
        {verified ? 'Verified improvement' : worse ? 'Air got worse after the action' : 'No clear change yet'}
      </h3>
      <p className="mt-2">
        <span className="tabular text-[32px] leading-none font-medium" data-testid="verification-effect">
          {v.effect > 0 ? '+' : ''}
          {fmt(v.effect, 1)}
        </span>{' '}
        <span className="text-text-2">µg/m³ PM2.5 vs the comparison ward</span>
      </p>
      <p className="text-text-2 mt-1 text-[13px]">
        95 % CI <span className="tabular text-text">{fmt(v.ci_low, 1)} to {fmt(v.ci_high, 1)}</span> · {METHOD[v.method]} · {wardName(v.treated_ward)}
        {v.control_ward ? ` vs ${wardName(v.control_ward)}` : ''}
      </p>
      <div className="mt-3 h-[200px]" role="img" aria-label={`Treated ward readings against the expected range without action, before and after the action. Effect ${fmt(v.effect, 1)} µg/m³.`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis
              dataKey="ts"
              type="number"
              scale="time"
              domain={['dataMin', 'dataMax']}
              tickFormatter={(t: number) => fmtDateTime(new Date(t).toISOString())}
              tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }}
              tickLine={false}
              axisLine={{ stroke: 'var(--line)' }}
              minTickGap={60}
            />
            <YAxis width={40} tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }} tickLine={false} axisLine={false} />
            <Tooltip content={(p) => <Tip {...(p as TooltipContentProps<number, string>)} />} />
            <Area dataKey="band" stroke="none" fill="var(--text-2)" fillOpacity={0.2} isAnimationActive={false} />
            <Line dataKey="p50" stroke="var(--text-2)" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
            <Scatter dataKey="observed" fill="var(--text)" isAnimationActive={false} />
            {actionAt && <ReferenceLine x={actionAt} stroke="var(--text)" strokeDasharray="3 3" label={{ value: 'Action', position: 'insideTopLeft', fill: 'var(--text)', fontSize: 12 }} />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="text-text-2 mt-1 text-[12px]">● Treated ward, observed · band and dashed line: expected without action (from the comparison ward)</p>
      {v.warnings.length > 0 && (
        <ul className="mt-3 grid gap-1 text-[13px]" aria-label="Warnings">
          {v.warnings.map((w) => (
            <li key={w}>! {w}</li>
          ))}
        </ul>
      )}
      <ProvenanceChip p={v.provenance} className="mt-3" />
    </section>
  );
}
