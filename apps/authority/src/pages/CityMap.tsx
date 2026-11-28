// City Map (C1 builds the full layer set + drawer). P0: full-screen map, ward NAQI choropleth, stations, KPI strip.
import { lazy, Suspense, useMemo } from 'react';
import { Link, useSearchParams } from 'react-router';
import { KpiTile } from '@/components/KpiTile';
import { NaqiChip } from '@/components/NaqiChip';
import { PageTransition } from '@/components/PageTransition';
import { ErrorState, StaleBanner } from '@/components/StateViews';
import { Skeleton } from '@/components/ui/skeleton';
import { useAirWards, useIncidents, useStations, useWards } from '@/lib/api/hooks';
import { ageLabel, ageMinutes } from '@/lib/format';
import { bandFor } from '@/lib/naqi';

const WardMap = lazy(() => import('@/components/map/WardMap'));
const OPEN = ['detected', 'investigating', 'awaiting_approval', 'action_assigned', 'verifying'];

export default function CityMap() {
  const [params, setParams] = useSearchParams();
  const wards = useWards();
  const airWards = useAirWards();
  const stations = useStations();
  const incidents = useIncidents();

  const names = useMemo(() => new Map(wards.data?.features.map((f) => [f.properties.id, f.properties.name])), [wards.data]);
  const kpi = useMemo(() => {
    const rows = airWards.data ?? [];
    if (!rows.length) return null;
    const mean = rows.reduce((t, r) => t + r.naqi.value, 0) / rows.length;
    const worst = rows.reduce((a, b) => (b.naqi.value > a.naqi.value ? b : a));
    const newest = rows.map((r) => r.naqi.provenance.observed_at ?? r.naqi.provenance.generated_at).sort().at(-1);
    return { mean, worst, newest, stale: rows.some((r) => r.naqi.provenance.stale) };
  }, [airWards.data]);
  const active = incidents.data?.filter((i) => OPEN.includes(i.status)) ?? [];
  const freshMin = ageMinutes(kpi?.newest);

  return (
    <PageTransition className="relative flex h-full flex-col">
      <h1 className="sr-only">City Map</h1>
      <section aria-label="City summary" className="bg-bg grid shrink-0 grid-cols-2 gap-2 p-2 md:grid-cols-4 md:p-3">
        <KpiTile
          label="City NAQI"
          loading={airWards.isPending}
          value={kpi ? <NaqiChip value={kpi.mean} size="lg" /> : '–'}
          meta={kpi ? `Mean of ${airWards.data!.length} wards · ${ageLabel(kpi.newest)}` : undefined}
        />
        <KpiTile
          label="Worst ward"
          loading={airWards.isPending}
          value={kpi ? names.get(kpi.worst.ward_id) ?? kpi.worst.ward_id : '–'}
          meta={kpi ? `NAQI ${kpi.worst.naqi.value} · ${bandFor(kpi.worst.naqi.value).label}` : undefined}
        />
        <KpiTile
          label="Active incidents"
          loading={incidents.isPending}
          value={active.length}
          meta={active[0] ? <Link className="text-accent hover:underline" to={`/incident/${active[0].id}`}>Open the latest</Link> : 'None open'}
        />
        <KpiTile label="Data freshness" loading={airWards.isPending} value={freshMin ?? '–'} unit="min" meta="Newest ward reading" />
      </section>
      {kpi?.stale && <StaleBanner className="mx-3 mb-2" />}
      <div className="relative min-h-[420px] flex-1">
        {wards.isError ? (
          <ErrorState className="p-6" error={wards.error} onRetry={() => void wards.refetch()} title="Could not load ward boundaries" />
        ) : (
          <Suspense fallback={<Skeleton className="h-full w-full rounded-none" />}>
            <WardMap
              wards={wards.data}
              wardNaqi={airWards.data}
              stations={stations.data}
              focusWard={params.get('ward')}
              onWardClick={(id) => setParams({ ward: id }, { replace: true })}
            />
          </Suspense>
        )}
        <Legend />
      </div>
    </PageTransition>
  );
}

/** Legend bottom-left (Jakob's law, §12.3): band colour always with its name. */
function Legend() {
  return (
    <div className="bg-surface absolute bottom-3 left-3 z-[400] rounded-[10px] p-2 text-[12px] leading-4 sm:p-3" aria-label="NAQI legend">
      <p className="text-text-2 mb-2">Ward NAQI</p>
      <ul className="grid gap-1">
        {[25, 75, 150, 250, 350, 450].map((v) => {
          const b = bandFor(v);
          return (
            <li key={b.band} className="flex items-center gap-2">
              <span aria-hidden className="size-3 rounded-[3px]" style={{ background: b.fill }} />
              <span>{b.label}</span>
              <span className="tabular text-text-2 ml-auto hidden pl-3 sm:inline">
                {b.min}–{b.max}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
