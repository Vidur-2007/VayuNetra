// Forecast & Early Warning (C4): station/ward picker, chart with the p10–p90 band + CAMS + persistence +
// observed, the NAQI 200 threshold and its crossing marker (bright moment), episode card, wards at risk,
// model error vs CAMS and persistence. Primary action: "Issue advisory" (POST /api/alerts).
import { lazy, Suspense, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import type { Episode, Forecast as ForecastT, Pollutant } from '@/contract/types';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { ProvenanceChip } from '@/components/ProvenanceChip';
import { EmptyState, ErrorState, QueryView, StaleBanner } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { AdvisoryDialog } from '@/components/forecast/AdvisoryDialog';
import { useEpisodes, useForecast, useStations, useTrustMetrics, useWardName, useWards } from '@/lib/api/hooks';
import { useAgeNow } from '@/lib/clock';
import { ageMinutes, fmt, fmtDateTime, fmtTime, humanize, modelLabel } from '@/lib/format';
import { THRESHOLD } from '@/lib/naqi';
import { cn } from '@/lib/utils';

const ForecastChart = lazy(() => import('@/components/forecast/ForecastChart').then((m) => ({ default: m.ForecastChart })));

/** First p50 crossing of the threshold in either direction (kept here so the page doesn't load Recharts eagerly). */
function findCross(f: ForecastT | undefined, threshold: number) {
  const pts = f?.points ?? [];
  for (let i = 1; i < pts.length; i++) if (pts[i - 1].p50 > threshold !== pts[i].p50 > threshold) return { at: pts[i].valid_at, up: pts[i].p50 > threshold };
  return null;
}
type Unit = 'naqi' | 'pm25' | 'pm10';
const UNITS: { id: Unit; label: string }[] = [
  { id: 'pm25', label: 'PM2.5' },
  { id: 'pm10', label: 'PM10' },
  { id: 'naqi', label: 'NAQI' },
];
const STALE_AFTER_MIN = 6 * 60;

function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { id: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="bg-surface inline-flex rounded-[10px] p-0.5">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="radio"
          aria-checked={value === o.id}
          onClick={() => onChange(o.id)}
          className={cn('min-h-11 rounded-[5px] px-3 text-[14px] transition-colors md:min-h-8', value === o.id ? 'bg-surface-2 text-text font-medium' : 'text-text-2 hover:text-text')}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function EpisodeCard({ ep, wardName, affected }: { ep: Episode | undefined; wardName: string; affected: string[] }) {
  if (!ep)
    return (
      <section className="bg-surface rounded-[18px] p-4" aria-label="Episode">
        <h2 className="text-[20px] leading-7 font-semibold">Episode risk</h2>
        <EmptyState title={`No episode expected in ${wardName}`} body="The forecast does not cross NAQI 200 here in the next 72 hours." className="py-4" />
      </section>
    );
  const u = ep.provenance.uncertainty;
  return (
    <section className="bg-surface rounded-[18px] p-4" aria-label="Episode" data-testid="episode-card">
      <h2 className="text-[20px] leading-7 font-semibold">Episode risk</h2>
      <p className="mt-2 flex items-baseline gap-2">
        <span className="tabular text-[40px] leading-none font-medium" data-testid="episode-probability">
          {Math.round(ep.probability * 100)}
        </span>
        <span className="text-text-2">% chance NAQI goes above {ep.threshold}</span>
      </p>
      {u?.low !== undefined && u.high !== undefined && (
        <p className="text-text-2 mt-1 text-[13px]">
          Likely between <span className="tabular">{Math.round(u.low * 100)}–{Math.round(u.high * 100)}</span> %
        </p>
      )}
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[14px]">
        <div>
          <dt className="text-text-2 text-[13px]">Starts</dt>
          <dd className="tabular">{ep.start_at ? `${fmtDateTime(ep.start_at)}` : '–'}</dd>
        </div>
        <div>
          <dt className="text-text-2 text-[13px]">Peak</dt>
          <dd>
            {ep.peak_value !== undefined ? (
              <>
                <span className="tabular">{fmt(ep.peak_value)}</span> NAQI{ep.peak_at ? <span className="tabular text-text-2"> · {fmtTime(ep.peak_at)}</span> : null}
              </>
            ) : (
              '–'
            )}
          </dd>
        </div>
        <div>
          <dt className="text-text-2 text-[13px]">Duration</dt>
          <dd>{ep.duration_h !== undefined ? <><span className="tabular">{ep.duration_h}</span> h</> : '–'}</dd>
        </div>
        <div>
          <dt className="text-text-2 text-[13px]">Graded stage</dt>
          <dd>{ep.graded_stage ? `Stage ${ep.graded_stage}` : 'Not graded'}</dd>
        </div>
      </dl>
      <div className="mt-3">
        <p className="text-text-2 text-[13px]">Wards likely affected</p>
        <p className="text-[14px]" data-testid="affected-wards">
          {affected.length ? affected.join(', ') : wardName}
        </p>
      </div>
      <ProvenanceChip p={ep.provenance} className="mt-3" />
    </section>
  );
}

function ModelVsBaselines({ pollutant }: { pollutant: Unit }) {
  const metrics = useTrustMetrics();
  return (
    <section className="bg-surface rounded-[18px] p-4" aria-label="Forecast error vs baselines">
      <h2 className="text-[20px] leading-7 font-semibold">Model error vs CAMS</h2>
      <QueryView query={metrics} isEmpty={(d) => !d.some((m) => m.metric === 'mae')} empty={<EmptyState title="No evaluation yet" className="py-4" />}>
        {(rows) => {
          const model = `forecast_${pollutant === 'naqi' ? 'pm25' : pollutant}`;
          const mae = rows.filter((m) => m.metric === 'mae' && (m.model === model || m.model.startsWith('forecast')));
          const byH = new Map<number, { model?: number; cams?: number; persistence?: number; unitModel: string }>();
          for (const m of mae) {
            const h = m.horizon_h ?? 0;
            const r = byH.get(h) ?? { unitModel: m.model };
            r.model = m.value;
            if (m.baseline?.name === 'cams') r.cams = m.baseline.value;
            if (m.baseline?.name === 'persistence') r.persistence = m.baseline.value;
            byH.set(h, r);
          }
          const hs = [...byH.keys()].sort((a, b) => a - b);
          return (
            <>
              <table className="mt-2 w-full text-[14px]" data-testid="mae-table">
                <caption className="text-text-2 mb-1 text-left text-[13px]">Mean absolute error, µg/m³ · lower is better · {modelLabel(mae[0]?.model ?? model)}</caption>
                <thead className="text-text-2 border-line border-b text-[13px]">
                  <tr>
                    <th className="py-1.5 text-left font-normal">Ahead</th>
                    <th className="py-1.5 text-right font-normal">Model</th>
                    <th className="py-1.5 text-right font-normal">CAMS</th>
                    <th className="py-1.5 text-right font-normal">Persistence</th>
                  </tr>
                </thead>
                <tbody>
                  {hs.map((h) => {
                    const r = byH.get(h)!;
                    return (
                      <tr key={h} className="border-line border-b last:border-0">
                        <td className="tabular py-1.5">{h} h</td>
                        <td className="tabular py-1.5 text-right font-medium">{r.model ?? '–'}</td>
                        <td className="tabular text-text-2 py-1.5 text-right">{r.cams ?? '–'}</td>
                        <td className="tabular text-text-2 py-1.5 text-right">{r.persistence ?? '–'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="text-text-2 mt-2 text-[12px]">From {rows[0]?.split}.</p>
            </>
          );
        }}
      </QueryView>
    </section>
  );
}

const PREFERRED_TARGET = {
  ward: ['W121', 'W-KKP-01'],
  station: ['cpcb-site_294', 'st-sanathnagar'],
} as const satisfies Record<'ward' | 'station', readonly string[]>;

export default function Forecast() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const kind = (params.get('kind') === 'station' ? 'station' : 'ward') as 'ward' | 'station';
  const unit = (UNITS.some((u) => u.id === params.get('pollutant')) ? params.get('pollutant') : 'pm25') as Unit;
  const wards = useWards();
  const stations = useStations();
  // Integration I7: the default target must exist in the data actually served. Live ids first (Kukatpally W121,
  // Sanathnagar in the replay), then the mock ids, then whatever the API lists first.
  const defaultId = (k: 'ward' | 'station') => {
    const ids = k === 'ward' ? (wards.data?.features ?? []).map((w) => w.properties.id) : (stations.data ?? []).map((s) => s.id);
    const preferred = PREFERRED_TARGET[k];
    return preferred.find((p) => ids.includes(p)) ?? ids[0] ?? preferred[0];
  };
  const id = params.get('id') ?? defaultId(kind);
  const set = (patch: Record<string, string>) => setParams({ kind, pollutant: unit, id, ...patch }, { replace: true });

  const episodes = useEpisodes();
  const wardName = useWardName();
  const forecast = useForecast({ kind, id, pollutant: unit as Pollutant | 'naqi', explain: true });
  const [advisory, setAdvisory] = useState(false);

  const station = stations.data?.find((s) => s.id === id);
  const wardId = kind === 'ward' ? id : (station?.ward_id ?? '');
  const placeName = kind === 'ward' ? wardName(id) : (station?.name ?? id);
  const ep = episodes.data?.find((e) => e.ward_id === wardId);
  const affected = useMemo(() => (episodes.data ?? []).filter((e) => e.probability >= 0.5).map((e) => wardName(e.ward_id)), [episodes.data, wardName]);
  const atRisk = useMemo(() => [...(episodes.data ?? [])].sort((a, b) => b.probability - a.probability), [episodes.data]);

  const f = forecast.data;
  const th = THRESHOLD[unit];
  const cross = findCross(f, th.value);
  const startsAbove = (f?.points[0]?.p50 ?? 0) > th.value;
  const ageNow = useAgeNow(f?.issued_at);
  const ageMin = ageMinutes(f?.issued_at, ageNow);
  const stale = !!f && (f.provenance.stale || (ageMin ?? 0) > STALE_AFTER_MIN);

  const draft = `${placeName}: air quality is ${startsAbove ? 'Poor or worse now and forecast to stay so' : 'forecast to turn Poor'}${startsAbove ? (cross ? ` until about ${fmtTime(cross.at)} IST` : '') : cross ? ` from about ${fmtTime(cross.at)} IST` : ''}${ep ? ` (${Math.round(ep.probability * 100)} % chance of an episode${ep.duration_h ? `, about ${ep.duration_h} h` : ''})` : ''}. Children, older people and anyone with asthma or heart disease should stay indoors and avoid outdoor exercise.`;

  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader
        title={t('page.forecast')}
        description={t('page.forecast_desc')}
        actions={
          <Button variant="primary" onClick={() => setAdvisory(true)} disabled={!wardId} data-testid="issue-advisory">
            {t('action.issue_advisory')}
          </Button>
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Segmented
          label="Forecast for"
          value={kind}
          options={[
            { id: 'ward', label: 'Ward' },
            { id: 'station', label: 'Station' },
          ]}
          onChange={(k) => set({ kind: k, id: defaultId(k as 'ward' | 'station') })}
        />
        <label className="flex min-w-[14rem] flex-col gap-1 text-[13px]">
          <span className="text-text-2">{kind === 'ward' ? 'Ward' : 'Station'}</span>
          <select value={id} onChange={(e) => set({ id: e.target.value })} className="bg-surface border-line h-11 rounded-[10px] border px-3 text-[15px] md:h-9" data-testid="target-picker">
            {kind === 'ward'
              ? (wards.data?.features ?? []).map((w) => (
                  <option key={w.properties.id} value={w.properties.id}>
                    {w.properties.name}
                  </option>
                ))
              : (stations.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                    {s.is_simulated ? ' (simulated)' : ''}
                  </option>
                ))}
            {!(kind === 'ward' ? wards.data : stations.data) && <option value={id}>{id}</option>}
          </select>
        </label>
        <Segmented label="Pollutant" value={unit} options={UNITS} onChange={(p) => set({ pollutant: p })} />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,360px)]">
        <div className="grid min-w-0 content-start gap-4">
          <section className="bg-surface rounded-[18px] p-4" aria-labelledby="fc-title">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="fc-title" className="text-[20px] leading-7 font-semibold">
                {UNITS.find((u) => u.id === unit)!.label} · {placeName}
              </h2>
              {f && <ProvenanceChip p={f.provenance} />}
            </div>
            {forecast.isPending ? (
              <div className="mt-3" data-testid="state-loading">
                <Skeleton className="h-[260px] md:h-[320px]" />
              </div>
            ) : forecast.isError ? (
              <ErrorState error={forecast.error} onRetry={() => void forecast.refetch()} title="Could not load the forecast" />
            ) : !f?.points.length ? (
              <EmptyState title="No forecast for this place yet" body="The model has not issued a forecast here. Try another ward or station." />
            ) : (
              <>
                {stale && (
                  <StaleBanner className="mt-3">
                    Issued {fmtDateTime(f.issued_at)} IST, {Math.round((ageMin ?? 0) / 60)} h ago. A newer forecast has not arrived.
                  </StaleBanner>
                )}
                <Summary f={f} unit={unit} cross={cross} startsAbove={startsAbove} />
                <div className="mt-3">
                  <Suspense fallback={<Skeleton className="h-[260px] md:h-[320px]" />}>
                    <ForecastChart forecast={f} unit={unit} />
                  </Suspense>
                </div>
                {f.drivers && f.drivers.length > 0 && <Drivers f={f} />}
              </>
            )}
          </section>
          <ModelVsBaselines pollutant={unit} />
        </div>

        <div className="grid min-w-0 content-start gap-4">
          <EpisodeCard ep={ep} wardName={wardName(wardId)} affected={affected} />
          <section className="bg-surface rounded-[18px] p-4" aria-label="Wards at risk">
            <h2 className="text-[20px] leading-7 font-semibold">Wards at risk</h2>
            <QueryView query={episodes} isEmpty={(d) => !d.length} empty={<EmptyState title="No ward is expected to cross NAQI 200" className="py-4" />}>
              {() => (
                <ul className="mt-2" data-testid="ward-risk-list">
                  {atRisk.map((e) => (
                    <li key={e.ward_id}>
                      <button
                        type="button"
                        onClick={() => set({ kind: 'ward', id: e.ward_id })}
                        aria-current={kind === 'ward' && id === e.ward_id}
                        className={cn('hover:bg-surface-2 flex min-h-11 w-full items-center justify-between gap-3 rounded-[10px] px-2 text-left text-[14px] transition-colors', kind === 'ward' && id === e.ward_id && 'bg-surface-2')}
                      >
                        <span className="truncate">{wardName(e.ward_id)}</span>
                        <span className="tabular text-text-2 shrink-0 text-[13px]">
                          {Math.round(e.probability * 100)} %{e.graded_stage ? ` · stage ${e.graded_stage}` : ''}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </QueryView>
          </section>
        </div>
      </div>

      <AdvisoryDialog open={advisory} onOpenChange={setAdvisory} wardId={wardId} wardName={wardName(wardId)} draft={draft} defaultSeverity={ep && ep.probability >= 0.7 ? 'severe' : 'warning'} />
    </PageTransition>
  );
}

function Summary({ f, unit, cross, startsAbove }: { f: ForecastT; unit: Unit; cross: { at: string; up: boolean } | null; startsAbove: boolean }) {
  const peak = f.points.reduce((a, b) => (b.p50 > a.p50 ? b : a));
  const u = unit === 'naqi' ? '' : ' µg/m³';
  return (
    <p className="mt-2 text-[15px] leading-6" data-testid="forecast-summary">
      Peak <span className="tabular text-[20px]">{fmt(peak.p50)}</span>
      {u} at <span className="tabular">{fmtTime(peak.valid_at)}</span> IST
      <span className="text-text-2">
        , likely <span className="tabular">{fmt(peak.p10)}–{fmt(peak.p90)}</span>
        {u}.{' '}
      </span>
      {cross ? (
        <span data-testid="crossing-text">
          {cross.up ? 'Crosses the NAQI 200 line at ' : 'Above the NAQI 200 line until '}
          <span className="tabular">{fmtTime(cross.at)}</span> IST.
        </span>
      ) : (
        <span className="text-text-2" data-testid="crossing-text">
          {startsAbove ? 'Stays above the NAQI 200 line.' : 'Stays below the NAQI 200 line.'}
        </span>
      )}
      <span className="text-text-2"> Model {f.model_version}.</span>
    </p>
  );
}

function Drivers({ f }: { f: ForecastT }) {
  const max = Math.max(...f.drivers!.map((d) => Math.abs(d.impact)));
  return (
    <details className="mt-4">
      <summary className="text-text-2 hover:text-text min-h-9 cursor-pointer text-[13px]">What drives this forecast</summary>
      <ul className="mt-2 grid gap-1.5 text-[13px]" data-testid="drivers">
        {f.drivers!.map((d) => (
          <li key={d.feature} className="grid grid-cols-[10rem_1fr_4rem] items-center gap-3">
            <span className="truncate">{humanize(d.feature)}</span>
            <span className="bg-line relative h-1.5 rounded-[2px]">
              <span className="bg-text-2 absolute inset-y-0 rounded-[2px]" style={{ left: d.impact < 0 ? `${50 - (Math.abs(d.impact) / max) * 50}%` : '50%', width: `${(Math.abs(d.impact) / max) * 50}%` }} />
            </span>
            <span className="tabular text-text-2 text-right">
              {d.impact > 0 ? '+' : ''}
              {d.impact}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
