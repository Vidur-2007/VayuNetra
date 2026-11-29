// Trust & Model Centre (C8): Data sources · Models · Evaluation · Limitations, on a 4 % blueprint grid (§12.6).
// Every number comes from /api/trust/metrics + /api/trust/sources (A) and /api/intel/metrics (B).
// Bright moment: the model vs CAMS forecast-error comparison.
import { lazy, Suspense, useMemo } from 'react';
import type { ModelMetric } from '@/contract/types';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, ErrorState, LoadingState, QueryView, StaleBanner } from '@/components/StateViews';
import { Skeleton } from '@/components/ui/skeleton';
import type { ErrorRow } from '@/components/trust/ErrorBars';
import { useIntelMetrics, useTrustMetrics, useTrustSources } from '@/lib/api/hooks';
import { ageLabel, fmtDateTime, modelLabel } from '@/lib/format';

const ErrorBars = lazy(() => import('@/components/trust/ErrorBars').then((m) => ({ default: m.ErrorBars })));

const SECTIONS = [
  ['sources', 'Data sources'],
  ['models', 'Models'],
  ['evaluation', 'Evaluation'],
  ['limitations', 'Limitations'],
] as const;

/** A metric from a fixture or stub split is a placeholder, not an evaluation result. */
const isPlaceholder = (m: ModelMetric) => /fixture|stub|placeholder/i.test(`${m.split} ${m.version}`);

function Placeholder({ show }: { show: boolean }) {
  if (!show) return null;
  return <span className="text-text-2 ml-1 text-[12px]">· placeholder until the evaluation runs</span>;
}

function find(rows: ModelMetric[], model: string | RegExp, metric: string) {
  return rows.find((m) => (typeof model === 'string' ? m.model === model : model.test(m.model)) && m.metric === metric);
}

function Stat({ label, m, unit = '', percent = false, testId }: { label: string; m?: ModelMetric; unit?: string; percent?: boolean; testId?: string }) {
  return (
    <div className="bg-surface-2 rounded-[6px] p-3" data-testid={testId}>
      <dt className="text-text-2 text-[13px]">{label}</dt>
      <dd className="mt-1">
        {m ? (
          <>
            <span className="tabular text-[22px]">{percent ? `${Math.round(m.value * 100)}` : m.value}</span>
            <span className="text-text-2 text-[13px]">{percent ? ' %' : unit ? ` ${unit}` : ''}</span>
            {m.baseline && (
              <span className="text-text-2 block text-[12px]">
                vs {modelLabel(m.baseline.name)} <span className="tabular">{percent ? `${Math.round(m.baseline.value * 100)} %` : m.baseline.value}</span>
              </span>
            )}
            <span className="text-text-2 block text-[12px]">
              {m.split}
              <Placeholder show={isPlaceholder(m) && !/placeholder/i.test(m.split)} />
            </span>
          </>
        ) : (
          <span className="text-text-2 text-[14px]">Not reported yet</span>
        )}
      </dd>
    </div>
  );
}

export default function Trust() {
  const sources = useTrustSources();
  const metrics = useTrustMetrics();
  const intel = useIntelMetrics();

  const all = useMemo(() => [...(metrics.data ?? []), ...(intel.data ?? [])], [metrics.data, intel.data]);
  const forecastModel = useMemo(() => all.find((m) => m.model.startsWith('forecast'))?.model, [all]);
  const errorRows: ErrorRow[] = useMemo(() => {
    const byH = new Map<number, ErrorRow>();
    for (const m of all.filter((x) => x.model === forecastModel && x.metric === 'mae' && x.horizon_h !== undefined)) {
      const r = byH.get(m.horizon_h!) ?? { horizon: `${m.horizon_h} h` };
      r.model = m.value;
      if (m.baseline?.name === 'cams') r.cams = m.baseline.value;
      if (m.baseline?.name === 'persistence') r.persistence = m.baseline.value;
      byH.set(m.horizon_h!, r);
    }
    return [...byH.entries()].sort((a, b) => a[0] - b[0]).map(([, r]) => r);
  }, [all, forecastModel]);
  const coverage = all.filter((m) => m.model === forecastModel && m.metric === 'p10_p90_coverage').sort((a, b) => (a.horizon_h ?? 0) - (b.horizon_h ?? 0));
  const models = useMemo(() => {
    const g = new Map<string, ModelMetric[]>();
    for (const m of all) g.set(m.model, [...(g.get(m.model) ?? []), m]);
    return [...g.entries()];
  }, [all]);
  const beatsCams = errorRows.filter((r) => r.model !== undefined && r.cams !== undefined && r.model < r.cams).length;
  const placeholderModels = models.filter(([, ms]) => ms.every(isPlaceholder)).length;
  const failing = sources.data?.filter((s) => !s.ok) ?? [];

  return (
    <PageTransition className="bg-blueprint min-h-full p-4 md:p-6">
      <PageHeader title="Trust & Model Centre" description="Where the data comes from, how fresh it is, how well the models do against simple baselines, and what they cannot do." />
      <nav aria-label="On this page" className="mb-4 flex flex-wrap gap-2 text-[14px]">
        {SECTIONS.map(([id, label]) => (
          <a key={id} href={`#${id}`} className="bg-surface hover:bg-surface-2 inline-flex min-h-10 items-center rounded-[6px] px-3 md:min-h-8">
            {label}
          </a>
        ))}
      </nav>

      <div className="grid gap-4">
        <section id="sources" aria-labelledby="h-sources" className="bg-surface scroll-mt-4 overflow-x-auto rounded-[10px] p-4">
          <h2 id="h-sources" className="text-[20px] leading-7 font-semibold">
            Data sources
          </h2>
          {failing.length > 0 && <StaleBanner className="mt-2">{failing.map((s) => s.provider).join(', ')} not answering: views that use it show the last saved data.</StaleBanner>}
          <QueryView query={sources} isEmpty={(d) => !d.length} empty={<EmptyState title="No sources reported" />}>
            {(rows) => (
              <table className="mt-3 w-full min-w-[640px] text-left text-[14px]" data-testid="sources-table">
                <thead className="text-text-2 border-line border-b text-[13px]">
                  <tr>
                    <th className="py-2 pr-3 font-normal">Provider</th>
                    <th className="py-2 pr-3 font-normal">Last success</th>
                    <th className="py-2 pr-3 text-right font-normal">Freshness</th>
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
                      <td className="text-text-2 py-2 pr-3">{s.last_success ? `${ageLabel(s.last_success)} · ${fmtDateTime(s.last_success)} IST` : 'never'}</td>
                      <td className="tabular py-2 pr-3 text-right">{s.freshness_min !== undefined ? `${s.freshness_min} min` : '–'}</td>
                      <td className="py-2 pr-3">{s.ok ? '✓ OK' : '✗ Failing'}</td>
                      <td className="text-text-2 py-2 text-[13px]">{s.licence}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </QueryView>
        </section>

        <section id="models" aria-labelledby="h-models" className="bg-surface scroll-mt-4 overflow-x-auto rounded-[10px] p-4">
          <h2 id="h-models" className="text-[20px] leading-7 font-semibold">
            Models
          </h2>
          {metrics.isPending || intel.isPending ? (
            <LoadingState rows={3} className="mt-3" />
          ) : metrics.isError && intel.isError ? (
            <ErrorState
              error={metrics.error}
              onRetry={() => {
                void metrics.refetch();
                void intel.refetch();
              }}
            />
          ) : !models.length ? (
            <EmptyState title="No model has reported metrics yet" />
          ) : (
            <>
              {placeholderModels > 0 && (
                <p className="text-text-2 mt-1 text-[13px]" data-testid="placeholder-note">
                  {placeholderModels} of {models.length} models still report placeholder numbers from fixtures. They are shown as placeholders, not as results.
                </p>
              )}
              <table className="mt-3 w-full min-w-[560px] text-left text-[14px]" data-testid="models-table">
                <thead className="text-text-2 border-line border-b text-[13px]">
                  <tr>
                    <th className="py-2 pr-3 font-normal">Model</th>
                    <th className="py-2 pr-3 font-normal">Version</th>
                    <th className="py-2 pr-3 font-normal">Evaluated on</th>
                    <th className="py-2 pr-3 font-normal">Computed</th>
                    <th className="py-2 text-right font-normal">Metrics</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map(([name, ms]) => (
                    <tr key={name} className="border-line border-b last:border-0">
                      <td className="py-2 pr-3">{modelLabel(name)}</td>
                      <td className="tabular text-text-2 py-2 pr-3">{ms[0].version}</td>
                      <td className="text-text-2 py-2 pr-3">
                        {ms[0].split}
                        <Placeholder show={ms.every(isPlaceholder) && !/placeholder/i.test(ms[0].split)} />
                      </td>
                      <td className="text-text-2 py-2 pr-3">{fmtDateTime(ms[0].computed_at)} IST</td>
                      <td className="tabular py-2 text-right">{ms.length}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {metrics.isError && <ErrorState error={metrics.error} onRetry={() => void metrics.refetch()} title="Data model metrics did not load" />}
              {intel.isError && <ErrorState error={intel.error} onRetry={() => void intel.refetch()} title="Intelligence metrics did not load" />}
            </>
          )}
        </section>

        <section id="evaluation" aria-labelledby="h-eval" className="bg-surface scroll-mt-4 rounded-[10px] p-4">
          <h2 id="h-eval" className="text-[20px] leading-7 font-semibold">
            Evaluation
          </h2>
          <h3 className="mt-3 text-[15px] font-semibold">Forecast error vs CAMS and persistence</h3>
          {metrics.isPending ? (
            <Skeleton className="mt-2 h-[260px]" />
          ) : !errorRows.length ? (
            <EmptyState title="No forecast error reported yet" className="py-4" />
          ) : (
            <>
              <p className="text-text-2 text-[13px]" data-testid="beats-cams">
                Mean absolute error of PM2.5, µg/m³, lower is better. The model beats CAMS at <span className="tabular text-text">{beatsCams}</span> of <span className="tabular text-text">{errorRows.length}</span> horizons.
                {all.some((m) => m.model === forecastModel && isPlaceholder(m)) && ' These are placeholder numbers until the evaluation runs.'}
              </p>
              <div className="mt-2">
                <Suspense fallback={<Skeleton className="h-[260px]" />}>
                  <ErrorBars rows={errorRows} metric="Mean absolute error" />
                </Suspense>
              </div>
            </>
          )}

          <h3 className="mt-5 text-[15px] font-semibold">Forecast intervals</h3>
          <p className="text-text-2 text-[13px]">Share of observations inside the p10–p90 band. A well-calibrated model is near 80 %.</p>
          <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="coverage">
            {coverage.length ? coverage.map((m) => <Stat key={m.horizon_h} label={`${m.horizon_h} h ahead`} m={m} percent />) : <Stat label="Coverage" />}
            <Stat label="RMSE" m={find(all, forecastModel ?? 'forecast', 'rmse')} unit="µg/m³" />
            <Stat label="Bias" m={find(all, forecastModel ?? 'forecast', 'bias')} unit="µg/m³" />
          </dl>

          <h3 className="mt-5 text-[15px] font-semibold">Detection and attribution</h3>
          <dl className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4" data-testid="detection">
            <Stat label="Anomaly precision" m={find(all, 'anomaly', 'precision')} percent />
            <Stat label="Anomaly recall" m={find(all, 'anomaly', 'recall')} percent />
            <Stat label="Episode precision" m={find(all, /episode/, 'precision')} percent />
            <Stat label="Episode recall" m={find(all, /episode/, 'recall')} percent />
            <Stat label="Attribution top-1" m={find(all, 'attribution', 'top1_accuracy')} percent testId="attr-top1" />
            <Stat label="Attribution top-3" m={find(all, 'attribution', 'top3_accuracy')} percent />
          </dl>

          <h3 className="mt-5 text-[15px] font-semibold">Agents</h3>
          <dl className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4" data-testid="agents">
            <Stat label="Tool selection accuracy" m={find(all, 'agents', 'tool_selection_accuracy')} percent />
            <Stat label="Evidence citation accuracy" m={find(all, 'agents', 'evidence_citation_accuracy')} percent />
            <Stat label="Unnecessary calls per run" m={find(all, 'agents', 'unnecessary_calls_per_run')} />
            <Stat label="Median run latency" m={find(all, 'agents', 'p50_latency_s')} unit="s" />
          </dl>
        </section>

        <section id="limitations" aria-labelledby="h-lim" className="bg-surface scroll-mt-4 rounded-[10px] p-4" data-testid="limitations">
          <h2 id="h-lim" className="text-[20px] leading-7 font-semibold">
            Limitations
          </h2>
          <ul className="mt-2 grid max-w-prose gap-2 text-[15px] leading-6">
            <li>Source contributions are evidence-weighted ranges, not measured source apportionment. Chemical speciation would be needed to confirm a source.</li>
            <li>Low-cost sensors, traffic volumes and factory stacks are simulated. Every simulated value is marked ◇ Simulated.</li>
            <li>The demo runs on replayed episodes (Diwali 2025, Bhogi 2026). Replay values are marked ⟲ Replay and are aged against the replay clock.</li>
            <li>Action effects and costs are assumptions from the catalogue, not measured outcomes. Only the verification card reports what was observed after an action.</li>
            <li>Verification compares the treated ward with one comparison ward. If the two wards stop moving together, the estimate is weaker; its warnings say when.</li>
            <li>Ward boundaries are simplified Voronoi cells around locality centres, not official GHMC wards.</li>
            <li>Agents explain and route; they never produce a number. Every number shown comes from a deterministic engine.</li>
          </ul>
        </section>
      </div>
    </PageTransition>
  );
}
