// Trust & Model Centre (C8 adds evaluation charts and limitations). P0: data sources and model metrics, from
// /api/trust/* (A) and /api/intel/metrics (B). Blueprint-grid background (§12.6).
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, QueryView } from '@/components/StateViews';
import { useIntelMetrics, useTrustMetrics, useTrustSources } from '@/lib/api/hooks';
import type { ModelMetric } from '@/contract/types';
import { ageLabel, metricLabel, modelLabel } from '@/lib/format';

function MetricsTable({ rows, testId }: { rows: ModelMetric[]; testId: string }) {
  return (
    <table className="mt-3 w-full min-w-[560px] text-left text-[14px]" data-testid={testId}>
      <thead className="text-text-2 border-line border-b text-[13px]">
        <tr>
          <th className="py-2 pr-3 font-normal">Model</th>
          <th className="py-2 pr-3 font-normal">Metric</th>
          <th className="py-2 pr-3 text-right font-normal">Horizon</th>
          <th className="py-2 pr-3 text-right font-normal">Value</th>
          <th className="py-2 text-right font-normal">Baseline</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((m, i) => (
          <tr key={`${m.model}-${m.metric}-${m.horizon_h ?? ''}-${i}`} className="border-line border-b last:border-0">
            <td className="py-2 pr-3">
              {modelLabel(m.model)} <span className="text-text-2 text-[12px]">{m.version}</span>
            </td>
            <td className="py-2 pr-3">{metricLabel(m.metric)}</td>
            <td className="tabular py-2 pr-3 text-right">{m.horizon_h !== undefined ? `${m.horizon_h} h` : '–'}</td>
            <td className="tabular py-2 pr-3 text-right">{m.value}</td>
            <td className="text-text-2 py-2 text-right">
              {m.baseline ? (
                <>
                  {modelLabel(m.baseline.name)} <span className="tabular">{m.baseline.value}</span>
                </>
              ) : (
                '–'
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Trust() {
  const sources = useTrustSources();
  const metrics = useTrustMetrics();
  const intel = useIntelMetrics();
  return (
    <PageTransition className="bg-blueprint min-h-full p-4 md:p-6">
      <PageHeader title="Trust & Model Centre" description="Where the data comes from, how fresh it is, and how well the models do against simple baselines." />
      <div className="grid gap-4">
        <section className="bg-surface overflow-x-auto rounded-[10px] p-4" aria-label="Data sources">
          <h2 className="text-[20px] leading-7 font-semibold">Data sources</h2>
          <QueryView query={sources} isEmpty={(d) => !d.length} empty={<EmptyState title="No sources reported" />}>
            {(rows) => (
              <table className="mt-3 w-full min-w-[560px] text-left text-[14px]" data-testid="sources-table">
                <thead className="text-text-2 border-line border-b text-[13px]">
                  <tr>
                    <th className="py-2 pr-3 font-normal">Provider</th>
                    <th className="py-2 pr-3 font-normal">Last success</th>
                    <th className="py-2 pr-3 font-normal">Status</th>
                    <th className="py-2 font-normal">Licence</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.provider} className="border-line border-b last:border-0">
                      <td className="py-2 pr-3">
                        {s.provider}
                        {s.is_simulated && <span className="text-text-2 block text-[12px]">◇ Simulated</span>}
                      </td>
                      <td className="text-text-2 py-2 pr-3">{s.last_success ? ageLabel(s.last_success) : 'never'}</td>
                      <td className="py-2 pr-3">{s.ok ? '✓ OK' : '✗ Failing'}</td>
                      <td className="text-text-2 py-2 text-[13px]">{s.licence}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </QueryView>
        </section>
        <section className="bg-surface overflow-x-auto rounded-[10px] p-4" aria-label="Forecast and data models">
          <h2 className="text-[20px] leading-7 font-semibold">Data models</h2>
          <QueryView query={metrics} isEmpty={(d) => !d.length} empty={<EmptyState title="No metrics yet" />}>
            {(rows) => <MetricsTable rows={rows} testId="metrics-table" />}
          </QueryView>
        </section>
        <section className="bg-surface overflow-x-auto rounded-[10px] p-4" aria-label="Intelligence models and agents">
          <h2 className="text-[20px] leading-7 font-semibold">Attribution and agents</h2>
          <QueryView query={intel} isEmpty={(d) => !d.length} empty={<EmptyState title="No metrics yet" />}>
            {(rows) => <MetricsTable rows={rows} testId="intel-metrics-table" />}
          </QueryView>
        </section>
      </div>
    </PageTransition>
  );
}
