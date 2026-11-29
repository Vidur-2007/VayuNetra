// City Map (C1/C2): full-screen map, every layer, KPI strip, right drawer with provenance, one-time pulse for a
// new incident. Primary action: "Open incident" (drawer). Bright moment: the new-hotspot pulse.
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useReducedMotion } from 'motion/react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import type { Hotspot } from '@/contract/types';
import { api, qk } from '@/lib/api/endpoints';
import { compass, plumeFromWind } from '@/lib/geo';
import { useReplayNow } from '@/lib/clock';
import { cn } from '@/lib/utils';
import { KpiTile } from '@/components/KpiTile';
import { NaqiChip } from '@/components/NaqiChip';
import { OriginBadge } from '@/components/OriginBadge';
import { PageTransition } from '@/components/PageTransition';
import { ErrorState, StaleBanner } from '@/components/StateViews';
import { Skeleton } from '@/components/ui/skeleton';
import { LayerPanel } from '@/components/map/LayerPanel';
import { MapDrawer } from '@/components/map/MapDrawer';
import { LAYERS, type LayerId, type LayerStatus, type Selection } from '@/components/map/layers';
import type { CityMapData } from '@/components/map/CityMapCanvas';
import { useAirWards, useFeatures, useFires, useGrid, useHotspots, useIncident, useIncidents, useStations, useWardName, useWards, useWindField } from '@/lib/api/hooks';
import { ageLabel, ageMinutes, fmt, fmtTime } from '@/lib/format';
import { bandFor, bandForConcentration } from '@/lib/naqi';
import { usePulse } from '@/lib/notifications';

const CityMapCanvas = lazy(() => import('@/components/map/CityMapCanvas'));
const OPEN = ['detected', 'investigating', 'awaiting_approval', 'action_assigned', 'verifying'];
const STALE_MIN = 90;

const statusOf = (q: UseQueryResult<unknown>, count?: number): LayerStatus => ({
  loading: q.isPending && q.fetchStatus !== 'idle',
  error: q.isError ? q.error : undefined,
  retry: () => void q.refetch(),
  count,
});

export default function CityMap() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const reduced = useReducedMotion() ?? false;
  const [visible, setVisible] = useState<Record<LayerId, boolean>>(() => Object.fromEntries(LAYERS.map((l) => [l.id, l.initial])) as Record<LayerId, boolean>);
  const [sel, setSel] = useState<Selection | null>(() => (params.get('ward') ? { kind: 'ward', id: params.get('ward')! } : null));
  const { pulse, clear } = usePulse();
  const wardName = useWardName();

  const wards = useWards();
  const airWards = useAirWards();
  const stations = useStations();
  const incidents = useIncidents();
  const hotspots = useHotspots();
  const fires = useFires(24);
  const grid = useGrid('pm25', visible.heat);
  const wind = useWindField(visible.wind);
  const industrial = useFeatures('industrial', visible.industrial);
  const construction = useFeatures('construction', visible.construction);
  const school = useFeatures('school', visible.school || visible.buffers);
  const hospital = useFeatures('hospital', visible.hospital || visible.buffers);
  const replayNow = useReplayNow();

  const wardNaqi = useMemo(() => new Map(airWards.data?.map((w) => [w.ward_id, w.naqi])), [airWards.data]);
  const openIncidents = useMemo(() => incidents.data?.filter((i) => OPEN.includes(i.status)) ?? [], [incidents.data]);
  const features = useMemo(
    () => ({ industrial: industrial.data, construction: construction.data, school: school.data, hospital: hospital.data }),
    [industrial.data, construction.data, school.data, hospital.data],
  );
  // ---- C11: hotspot movement — a snapshot per replay hour, scrubbed with a slider.
  const [history, setHistory] = useState<{ clock: string; hotspots: Hotspot[] }[]>([]);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    if (!hotspots.data) return;
    const clock = replayNow !== undefined ? new Date(replayNow).toISOString() : new Date().toISOString();
    setHistory((h) => (h.at(-1)?.clock === clock ? [...h.slice(0, -1), { clock, hotspots: hotspots.data }] : [...h, { clock, hotspots: hotspots.data }].slice(-24)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hotspots.data]);
  const idx = at === null ? history.length - 1 : Math.min(at, history.length - 1);
  const shownHotspots = history[idx]?.hotspots ?? hotspots.data;
  const hotspotTrail = useMemo(() => {
    const m = new Map<string, [number, number][]>();
    for (const snap of history.slice(0, idx + 1)) for (const h of snap.hotspots) m.set(h.id, [...(m.get(h.id) ?? []), [h.centroid[1], h.centroid[0]]]);
    return m;
  }, [history, idx]);

  // ---- C11: population per ward (exposure overlay)
  const population = useMemo(() => {
    const m = new Map<string, number>();
    for (const f of wards.data?.features ?? []) if (f.properties.population) m.set(f.properties.id, f.properties.population);
    return m;
  }, [wards.data]);

  // ---- C10: plume cone for the newest open incident, baseline vs with the latest portfolio's actions
  const [scenarioMode, setScenarioMode] = useState<'baseline' | 'actions'>('baseline');
  const active = openIncidents[0];
  const activeDetail = useIncident(visible.scenario ? active?.id : undefined);
  const weather = useQuery({
    queryKey: qk.weatherNow({ lat: active?.lat, lng: active?.lng }),
    queryFn: ({ signal }) => api.weatherNow({ lat: active!.lat, lng: active!.lng }, signal),
    enabled: visible.scenario && !!active,
    staleTime: 5 * 60_000,
  });
  const plume = useMemo(() => {
    if (!active || !weather.data) return undefined;
    const w = weather.data;
    const cone = plumeFromWind([active.lat, active.lng], w.wind_dir_deg, w.wind_speed_ms);
    const pf = activeDetail.data?.investigation?.portfolios?.at(-1);
    const reduction = pf ? Math.min(0.9, (pf.scenario.immediate.low + pf.scenario.immediate.high) / 2 / pf.scenario.baseline_pm25) : 0;
    const after = active.peak_value * (1 - reduction);
    return {
      cone,
      reduction,
      hasActions: !!pf,
      baselineFill: bandForConcentration('pm25', active.peak_value).fill,
      withFill: bandForConcentration('pm25', after).fill,
      label: `Plume, next 3 h (display estimate): wind ${fmt(w.wind_speed_ms, 1)} m/s from ${compass(w.wind_dir_deg)} · PM2.5 ${fmt(active.peak_value)} µg/m³ at the source`,
      withLabel: `With the latest portfolio (under assumptions): about ${fmt(after)} µg/m³ at the source, ${Math.round(reduction * 100)} % lower`,
    };
  }, [active, weather.data, activeDetail.data]);

  const data: CityMapData = {
    wards: wards.data,
    wardNaqi,
    stations: stations.data,
    grid: grid.data,
    hotspots: shownHotspots,
    fires: fires.data,
    incidents: openIncidents,
    wind: wind.data,
    features,
    plume,
    scenarioMode: plume?.hasActions ? scenarioMode : 'baseline',
    population,
    hotspotTrail,
  };

  const status: Partial<Record<LayerId, LayerStatus>> = {
    wards: { ...statusOf(airWards, airWards.data?.length), ...(wards.isError ? { error: wards.error, retry: () => void wards.refetch() } : {}) },
    heat: statusOf(grid, grid.data?.features.length),
    hotspots: statusOf(hotspots, hotspots.data?.length),
    industrial: statusOf(industrial, industrial.data?.features.length),
    construction: statusOf(construction, construction.data?.features.length),
    school: statusOf(school, school.data?.features.length),
    hospital: statusOf(hospital, hospital.data?.features.length),
    fires: statusOf(fires, fires.data?.length),
    stations: statusOf(stations, stations.data?.length),
    incidents: statusOf(incidents, openIncidents.length),
    wind: reduced ? { note: 'Paused: reduced motion' } : statusOf(wind),
    scenario: !active ? { note: 'No open incident' } : statusOf(weather, plume ? 1 : undefined),
    population: wards.isPending ? { loading: true } : population.size ? { count: population.size } : { note: 'No data' },
    buffers: { ...statusOf(school), count: (school.data?.features.length ?? 0) + (hospital.data?.features.length ?? 0) || undefined },
  };

  const kpi = useMemo(() => {
    const rows = airWards.data ?? [];
    if (!rows.length) return null;
    const mean = rows.reduce((t, r) => t + r.naqi.value, 0) / rows.length;
    const worst = rows.reduce((a, b) => (b.naqi.value > a.naqi.value ? b : a));
    const newest = rows.map((r) => r.naqi.provenance.observed_at ?? r.naqi.provenance.generated_at).sort().at(-1);
    return { mean, worst, newest, origin: worst.naqi.provenance.origin, stale: rows.some((r) => r.naqi.provenance.stale) };
  }, [airWards.data]);
  const freshMin = ageMinutes(kpi?.newest);
  const isStale = !!kpi && (kpi.stale || (freshMin ?? 0) > STALE_MIN);

  const select = useCallback(
    (s: Selection | null) => {
      setSel(s);
      if (s?.kind === 'ward') setParams({ ward: s.id }, { replace: true });
      else if (params.has('ward')) setParams({}, { replace: true });
    },
    [params, setParams],
  );
  const selectedKey = sel?.kind === 'ward' ? `ward:${sel.id}` : null;

  return (
    <PageTransition className="relative flex h-full flex-col">
      <h1 className="sr-only">{t('page.map')}</h1>
      <section aria-label="City summary" className="grid shrink-0 grid-cols-2 gap-2 p-2 md:p-3 lg:grid-cols-4" data-testid="kpi-strip">
        <KpiTile
          label="City NAQI"
          loading={airWards.isPending}
          value={kpi ? <NaqiChip value={kpi.mean} size="lg" /> : '–'}
          meta={
            kpi ? (
              <>
                <OriginBadge origin={kpi.origin} /> · mean of {airWards.data!.length} wards · {ageLabel(kpi.newest)}
              </>
            ) : airWards.isError ? (
              'Not available'
            ) : undefined
          }
        />
        <KpiTile
          label="Worst ward"
          loading={airWards.isPending}
          value={
            kpi ? (
              <button type="button" className="hover:text-accent truncate text-left" onClick={() => select({ kind: 'ward', id: kpi.worst.ward_id })}>
                {wardName(kpi.worst.ward_id)}
              </button>
            ) : (
              '–'
            )
          }
          meta={
            kpi ? (
              <>
                NAQI <span className="tabular">{kpi.worst.naqi.value}</span> · {bandFor(kpi.worst.naqi.value).label}
              </>
            ) : undefined
          }
        />
        <KpiTile
          label="Active incidents"
          loading={incidents.isPending}
          value={incidents.isError ? '–' : openIncidents.length}
          meta={
            openIncidents[0] ? (
              <Link className="text-accent hover:underline" to={`/incident/${openIncidents[0].id}`}>
                Open the latest
              </Link>
            ) : incidents.isError ? (
              'Not available'
            ) : (
              'None open'
            )
          }
        />
        <KpiTile
          label="Data freshness"
          loading={airWards.isPending}
          value={freshMin ?? '–'}
          unit="min"
          meta={
            kpi ? (
              <>
                Newest ward reading · <OriginBadge origin={kpi.origin} />
              </>
            ) : undefined
          }
        />
      </section>
      {isStale && (
        <StaleBanner className="mx-2 mb-2 md:mx-3">
          Ward values are {freshMin} min old{kpi?.stale ? ' and come from a saved snapshot' : ''}. The map shows the last data received.
        </StaleBanner>
      )}
      <div className="relative isolate min-h-[460px] flex-1 overflow-hidden" data-drawer={sel ? 'open' : undefined}>
        {wards.isError && airWards.isError ? (
          <ErrorState
            className="p-6"
            error={wards.error}
            onRetry={() => {
              void wards.refetch();
              void airWards.refetch();
            }}
            title="Could not load the city map"
          />
        ) : (
          <Suspense fallback={<Skeleton className="h-full w-full rounded-none" data-testid="map-skeleton" />}>
            <CityMapCanvas
              data={data}
              visible={visible}
              focusWard={params.get('ward')}
              selectedKey={selectedKey}
              pulse={pulse}
              onPulseDone={clear}
              onSelect={select}
              reducedMotion={reduced}
            />
          </Suspense>
        )}
        {wards.isPending && <Skeleton className="absolute inset-0 z-[450] rounded-none opacity-60" />}
        <LayerPanel visible={visible} status={status} onToggle={(id, on) => setVisible((v) => ({ ...v, [id]: on }))} />
        {visible.scenario && plume && (
          <div className="bg-surface absolute top-3 left-1/2 z-[500] -translate-x-1/2 rounded-[10px] p-0.5 text-[13px]" role="radiogroup" aria-label="Plume scenario" data-testid="scenario-toggle">
            {(['baseline', 'actions'] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={(plume.hasActions ? scenarioMode : 'baseline') === m}
                disabled={m === 'actions' && !plume.hasActions}
                title={m === 'actions' && !plume.hasActions ? 'Run the optimiser in Mitigation Studio first' : undefined}
                onClick={() => setScenarioMode(m)}
                className={cn('min-h-11 rounded-[5px] px-3 disabled:opacity-40 md:min-h-8', (plume.hasActions ? scenarioMode : 'baseline') === m ? 'bg-surface-2 text-text' : 'text-text-2 hover:text-text')}
              >
                {m === 'baseline' ? 'Baseline' : 'With actions'}
              </button>
            ))}
          </div>
        )}
        {visible.hotspots && history.length > 1 && (
          <div className="bg-surface absolute right-3 bottom-10 z-[500] w-[min(16rem,calc(100%-1.5rem))] rounded-[18px] p-3 text-[12px]" data-testid="hotspot-slider">
            <label className="flex items-baseline justify-between gap-2">
              <span>Hotspots over time</span>
              <span className="tabular text-text-2">{idx === history.length - 1 ? 'now' : `${fmtTime(history[idx].clock)} IST`}</span>
            </label>
            <input
              type="range"
              min={0}
              max={history.length - 1}
              value={idx}
              onChange={(e) => setAt(Number(e.target.value) === history.length - 1 ? null : Number(e.target.value))}
              className="accent-accent mt-1 h-6 w-full"
              aria-label="Hotspot snapshot"
            />
            <span className="text-text-2">{history.length} snapshots · dotted line = path</span>
          </div>
        )}
        <Legend />
        <MapDrawer sel={sel} incidents={incidents.data ?? []} onClose={() => select(null)} />
      </div>
    </PageTransition>
  );
}

/** Legend bottom-left (Jakob's law): band colour always with its name, plus the map glyphs. */
function Legend() {
  // Open on desktop; collapsed on phones so the map stays visible.
  const [open] = useState(() => typeof window === 'undefined' || window.matchMedia('(min-width: 768px)').matches);
  return (
    <details className="bg-surface absolute bottom-3 left-3 z-[500] rounded-[18px] text-[12px] leading-4" open={open} data-testid="legend">
      <summary className="flex min-h-11 cursor-pointer items-center px-3 md:min-h-9">Ward NAQI</summary>
      <ol className="grid grid-cols-3 gap-x-3 gap-y-2 px-3 pb-3 sm:grid-cols-6 sm:gap-x-1" aria-label="NAQI bands">
        {[25, 75, 150, 250, 350, 450].map((v) => {
          const b = bandFor(v);
          return (
            <li key={b.band} className="min-w-0 sm:w-[4.5rem]">
              <span aria-hidden className="block h-2 rounded-[2px]" style={{ background: b.fill }} />
              <span className="mt-1 block truncate">{b.label}</span>
              <span className="tabular text-text-2 block">
                {b.min}–{b.max}
              </span>
            </li>
          );
        })}
      </ol>
    </details>
  );
}
