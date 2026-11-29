// 24h forecast strip with p10-p90 interval (master §7.2 Forecast = interval). Lazy-loaded with recharts.
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Area, AreaChart, Tooltip, XAxis, YAxis } from 'recharts';
import type { Forecast } from '@/contract/types';
import { bestTimeOutside } from '@/mocks/data/forecast';
import { ProvenanceLine } from './ProvenanceLine';
import { LoadingSkeleton } from './StateViews';

const CHART_HEIGHT = 128;

export function ForecastStrip({ forecast }: { forecast: Forecast }) {
  const { t } = useTranslation();
  const data = forecast.points.map((p) => ({
    hour: new Date(p.valid_at).getHours(),
    p10: p.p10,
    band: p.p90 - p.p10,
    p50: p.p50,
  }));
  const best = bestTimeOutside(forecast);

  // recharts' ResponsiveContainer sizes itself from a ResizeObserver that can read a 0-width box
  // on first paint (a well-known recharts flake) and then never re-measure, leaving the chart
  // permanently blank. Measuring the wrapper ourselves and passing explicit pixel dimensions to
  // AreaChart sidesteps it entirely.
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width;
      if (w) setWidth(Math.round(w));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div className="flex flex-col gap-2">
      <p className="font-display text-sm font-semibold">{t('my_air.forecast_24h')}</p>
      <div ref={wrapRef} className="w-full" style={{ height: CHART_HEIGHT }}>
        {width > 0 ? (
          <AreaChart width={width} height={CHART_HEIGHT} data={data} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
            <XAxis dataKey="hour" tickFormatter={(h: number) => `${h}:00`} interval={3} tick={{ fontSize: 11, fill: 'var(--text-2)' }} axisLine={false} tickLine={false} />
            <YAxis hide domain={[0, 'auto']} />
            <Tooltip
              formatter={(value, name) => (name === 'p50' ? [`${value} µg/m³`, 'PM2.5'] : [String(value ?? ''), String(name)])}
              labelFormatter={(h) => `${h}:00`}
            />
            <Area dataKey="p10" stackId="band" stroke="none" fill="transparent" />
            <Area dataKey="band" stackId="band" stroke="none" fill="var(--accent)" fillOpacity={0.12} />
            <Area dataKey="p50" stroke="var(--accent)" fill="none" strokeWidth={2} dot={false} />
          </AreaChart>
        ) : (
          <LoadingSkeleton rows={1} />
        )}
      </div>
      {best && (
        <p className="text-text-2 text-sm">
          {t('my_air.best_time_outside')}: <span className="text-text font-medium">{new Date(best.valid_at).getHours()}:00</span>
        </p>
      )}
      <ProvenanceLine provenance={forecast.provenance} />
    </div>
  );
}
