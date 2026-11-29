// Forecast error per horizon: model vs CAMS vs persistence (C8's bright moment). Lower is better.
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

export interface ErrorRow {
  horizon: string;
  model?: number;
  cams?: number;
  persistence?: number;
}

export function ErrorBars({ rows, metric }: { rows: ErrorRow[]; metric: string }) {
  return (
    <div className="h-[260px]" role="img" aria-label={`${metric} by forecast horizon for the model, CAMS and persistence. Lower is better.`} data-testid="error-bars">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2} barCategoryGap="24%">
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="horizon" tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }} tickLine={false} axisLine={{ stroke: 'var(--line)' }} />
          <YAxis width={40} tick={{ fontSize: 12, fill: 'var(--text-2)', fontFamily: 'var(--font-numbers)' }} tickLine={false} axisLine={false} />
          <Tooltip
            cursor={{ fill: 'var(--surface-2)' }}
            contentStyle={{ background: 'var(--surface-2)', border: 'none', borderRadius: 6, color: 'var(--text)', fontSize: 13 }}
            formatter={(v, name) => [`${v ?? "–"} µg/m³`, String(name)]}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} iconType="square" formatter={(v) => <span style={{ color: 'var(--text-2)' }}>{String(v)}</span>} />
          <Bar dataKey="model" name="VayuNetra model" fill="var(--accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="cams" name="CAMS" fill="var(--text-2)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="persistence" name="Persistence" fill="var(--text-2)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
