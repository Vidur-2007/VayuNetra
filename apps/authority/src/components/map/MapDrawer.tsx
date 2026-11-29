// Right drawer (C1): details for whatever was clicked, with provenance on every value and "Open incident".
import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { motion } from 'motion/react';
import { useQuery } from '@tanstack/react-query';
import { X } from 'lucide-react';
import type { Incident, Provenance, Reading, Station } from '@/contract/types';
import { NaqiFrom } from '@/components/NaqiChip';
import { OriginBadge } from '@/components/OriginBadge';
import { ProvenanceChip } from '@/components/ProvenanceChip';
import { EmptyState, ErrorState, LoadingState } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { api, qk } from '@/lib/api/endpoints';
import { useEpisodes, useWardName } from '@/lib/api/hooks';
import { useAgeNow } from '@/lib/clock';
import { ageLabel, fmt, fmtDateTime, humanize } from '@/lib/format';
import { drawer } from '@/lib/motion';
import { POLLUTANT_LABEL, UNIT_LABEL } from '@/lib/naqi';
import type { Selection } from './layers';

const OPEN = ['detected', 'investigating', 'awaiting_approval', 'action_assigned', 'verifying'];
const HEALTH: Record<Station['health'], { glyph: string; word: string }> = {
  ok: { glyph: '✓', word: 'Healthy' },
  stale: { glyph: '◷', word: 'Stale' },
  flatline: { glyph: '—', word: 'Flatline' },
  drift: { glyph: '↗', word: 'Drift' },
  offline: { glyph: '○', word: 'Offline' },
};

export function StationHealth({ health }: { health: Station['health'] }) {
  const h = HEALTH[health];
  return (
    <span className="inline-flex items-center gap-1.5" data-testid="station-health">
      <span aria-hidden>{h.glyph}</span>
      {h.word}
    </span>
  );
}

/** Value + unit + origin + age on one line (§12.10). */
function ValueRow({ label, value, unit, p }: { label: ReactNode; value: ReactNode; unit?: string; p?: Provenance }) {
  const replayNow = useAgeNow(p?.observed_at ?? p?.generated_at, p?.origin);
  return (
    <div className="border-line flex items-baseline justify-between gap-3 border-b py-2 last:border-0">
      <dt className="text-text-2 text-[13px]">{label}</dt>
      <dd className="text-right">
        <span className="tabular">{value}</span>
        {unit && <span className="text-text-2 text-[13px]"> {unit}</span>}
        {p && (
          <span className="text-text-2 block text-[12px]">
            <OriginBadge origin={p.origin} simulated={p.is_simulated} /> · {ageLabel(p.observed_at ?? p.generated_at, replayNow)}
          </span>
        )}
      </dd>
    </div>
  );
}

function Sparkline({ rows }: { rows: Reading[] }) {
  if (rows.length < 2) return null;
  const vals = rows.map((r) => r.value);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const w = 320;
  const h = 56;
  const d = vals.map((v, i) => `${i ? 'L' : 'M'}${((i / (vals.length - 1)) * w).toFixed(1)},${(h - 4 - ((v - min) / (max - min || 1)) * (h - 8)).toFixed(1)}`).join(' ');
  return (
    <figure className="mt-2">
      <svg viewBox={`0 0 ${w} ${h}`} className="h-14 w-full" role="img" aria-label={`PM2.5 over the last ${rows.length} hours, ${fmt(min)} to ${fmt(max)} µg/m³`}>
        <path d={d} fill="none" stroke="var(--text)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <figcaption className="text-text-2 tabular flex justify-between text-[12px]">
        <span>{rows.length} h ago</span>
        <span>
          {fmt(min)}–{fmt(max)} µg/m³
        </span>
        <span>now</span>
      </figcaption>
    </figure>
  );
}

function OpenIncident({ incidents }: { incidents: Incident[] }) {
  const { t } = useTranslation();
  if (!incidents.length) return <p className="text-text-2 text-[13px]">No open incident here.</p>;
  const i = incidents[0];
  return (
    <Button asChild variant="primary" className="w-full" data-testid="open-incident">
      <Link to={`/incident/${i.id}`}>{t('action.open_incident')}</Link>
    </Button>
  );
}

function WardBody({ id, incidents }: { id: string; incidents: Incident[] }) {
  const air = useQuery({ queryKey: qk.airNow({ ward_id: id }), queryFn: ({ signal }) => api.airNow({ ward_id: id }, signal) });
  const episodes = useEpisodes();
  const ep = episodes.data?.find((e) => e.ward_id === id);
  if (air.isPending) return <LoadingState rows={4} />;
  if (air.isError) return <ErrorState error={air.error} onRetry={() => void air.refetch()} />;
  const a = air.data;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <NaqiFrom naqi={a.naqi} dominant={a.naqi.dominant} size="lg" />
      </div>
      <ProvenanceChip p={a.naqi.provenance} className="justify-self-start" />
      {a.naqi.provenance.stale && <p className="text-[13px]">Served from a snapshot.</p>}
      <section>
        <h3 className="text-[14px] font-medium">Readings</h3>
        {a.readings.length ? (
          <dl>
            {a.readings.map((r) => (
              <ValueRow key={`${r.station_id}-${r.pollutant}`} label={POLLUTANT_LABEL[r.pollutant]} value={fmt(r.value, 1)} unit={UNIT_LABEL[r.unit]} p={r.provenance} />
            ))}
          </dl>
        ) : (
          <p className="text-text-2 text-[13px]">No readings in this ward.</p>
        )}
      </section>
      <section>
        <h3 className="text-[14px] font-medium">Weather</h3>
        <dl>
          <ValueRow label="Wind" value={`${fmt(a.weather.wind_speed_ms, 1)}`} unit={`m/s from ${Math.round(a.weather.wind_dir_deg)}°`} p={a.weather.provenance} />
          <ValueRow label="Temperature" value={fmt(a.weather.temp_c, 1)} unit="°C" />
          <ValueRow label="Humidity" value={fmt(a.weather.rh)} unit="%" />
          {a.weather.blh_m !== undefined && <ValueRow label="Boundary layer" value={fmt(a.weather.blh_m)} unit="m" />}
        </dl>
      </section>
      {ep && (
        <section className="bg-surface-2 rounded-[10px] p-3 text-[13px]">
          <p className="font-medium">Episode risk {Math.round(ep.probability * 100)} %</p>
          <p className="text-text-2">
            NAQI above {ep.threshold} from {fmtDateTime(ep.start_at)} IST{ep.graded_stage ? ` · stage ${ep.graded_stage}` : ''}
          </p>
          <Link to="/forecast" className="text-accent hover:underline">
            Open the forecast
          </Link>
        </section>
      )}
      <OpenIncident incidents={incidents.filter((i) => i.ward_id === id)} />
    </div>
  );
}

function StationBody({ s, incidents }: { s: Station; incidents: Incident[] }) {
  const series = useQuery({
    queryKey: qk.series({ station_id: s.id, pollutant: 'pm25', hours: 24 }),
    queryFn: ({ signal }) => api.series({ station_id: s.id, pollutant: 'pm25', hours: 24 }, signal),
  });
  return (
    <div className="grid gap-4">
      {s.naqi ? <NaqiFrom naqi={s.naqi} dominant={s.naqi.dominant} size="lg" /> : <p className="text-text-2 text-[13px]">No index: too few pollutants reported.</p>}
      {s.naqi && <ProvenanceChip p={s.naqi.provenance} className="justify-self-start" />}
      <dl>
        <ValueRow label="Sensor health" value={<StationHealth health={s.health} />} />
        <ValueRow label="Kind" value={humanize(s.kind)} />
        <ValueRow label="Provider" value={s.provider} />
        <ValueRow label="Data" value={<OriginBadge origin={s.is_simulated ? 'simulated' : 'observed'} />} />
      </dl>
      <section>
        <h3 className="text-[14px] font-medium">PM2.5, last 24 h</h3>
        {series.isPending ? (
          <LoadingState rows={1} />
        ) : series.isError ? (
          <ErrorState error={series.error} onRetry={() => void series.refetch()} />
        ) : series.data.length < 2 ? (
          <p className="text-text-2 text-[13px]">Not enough readings yet.</p>
        ) : (
          <>
            <Sparkline rows={series.data} />
            <p className="text-text-2 mt-1 text-[12px]">
              Latest {fmt(series.data.at(-1)!.value, 1)} µg/m³ · <OriginBadge origin={series.data.at(-1)!.provenance.origin} /> · {ageLabel(series.data.at(-1)!.provenance.observed_at)}
            </p>
          </>
        )}
      </section>
      <OpenIncident incidents={incidents.filter((i) => i.ward_id === s.ward_id)} />
    </div>
  );
}

export function MapDrawer({ sel, incidents, onClose }: { sel: Selection | null; incidents: Incident[]; onClose: () => void }) {
  const wardName = useWardName();
  const heading = useRef<HTMLHeadingElement>(null);
  const open = incidents.filter((i) => OPEN.includes(i.status));

  useEffect(() => {
    if (!sel) return;
    heading.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sel, onClose]);

  if (!sel) return null;

  let title = '';
  let body: ReactNode = null;
  switch (sel.kind) {
    case 'ward':
      title = wardName(sel.id);
      body = <WardBody id={sel.id} incidents={open} />;
      break;
    case 'station':
      title = sel.station.name;
      body = <StationBody s={sel.station} incidents={open} />;
      break;
    case 'hotspot': {
      const h = sel.hotspot;
      title = `Hotspot · ${h.ward_ids.map(wardName).join(', ')}`;
      body = (
        <div className="grid gap-4">
          <ProvenanceChip p={h.provenance} className="justify-self-start" />
          <dl>
            <ValueRow label="Severity" value={humanize(h.severity)} />
            <ValueRow label="PM2.5 peak" value={fmt(h.peak_pm25)} unit="µg/m³" p={h.provenance} />
            <ValueRow label="Duration" value={fmt(h.duration_h)} unit="h" />
            <ValueRow label="Exposure priority" value={h.exposure_priority.toFixed(2)} unit="of 1" />
            {h.provenance.uncertainty?.low !== undefined && (
              <ValueRow label="Interpolation interval" value={`${fmt(h.provenance.uncertainty.low)}–${fmt(h.provenance.uncertainty.high)}`} unit="µg/m³" />
            )}
          </dl>
          <section>
            <h3 className="text-[14px] font-medium">Why it ranks here</h3>
            <table className="mt-1 w-full text-[13px]">
              <thead className="text-text-2">
                <tr>
                  <th className="py-1 text-left font-normal">Factor</th>
                  <th className="py-1 text-right font-normal">Score</th>
                  <th className="py-1 text-right font-normal">Weight</th>
                </tr>
              </thead>
              <tbody>
                {h.factors.map((f) => (
                  <tr key={f.name} className="border-line border-t">
                    <td className="py-1">{humanize(f.name)}</td>
                    <td className="tabular py-1 text-right">{f.value.toFixed(2)}</td>
                    <td className="tabular py-1 text-right">{f.weight.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          {h.sensitive_sites.length > 0 && (
            <section>
              <h3 className="text-[14px] font-medium">Sensitive sites</h3>
              <ul className="text-[13px]">
                {h.sensitive_sites.map((s) => (
                  <li key={s.name} className="py-0.5">
                    {s.kind === 'school' ? 'School' : 'Hospital'} · {s.name}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <OpenIncident incidents={open.filter((i) => h.ward_ids.includes(i.ward_id))} />
        </div>
      );
      break;
    }
    case 'fire': {
      const f = sel.fire;
      title = 'Active fire';
      body = (
        <div className="grid gap-4">
          <ProvenanceChip p={f.provenance} className="justify-self-start" />
          <dl>
            <ValueRow label="Detected" value={`${fmtDateTime(f.detected_at)} IST`} p={f.provenance} />
            {f.frp !== undefined && <ValueRow label="Fire radiative power" value={fmt(f.frp, 1)} unit="MW" />}
            <ValueRow label="Confidence" value={humanize(f.confidence)} />
            <ValueRow label="Location" value={`${f.lat.toFixed(3)}, ${f.lng.toFixed(3)}`} />
          </dl>
        </div>
      );
      break;
    }
    case 'incident': {
      const i = sel.incident;
      title = `${POLLUTANT_LABEL[i.pollutant]} ${i.kind} · ${wardName(i.ward_id)}`;
      body = (
        <div className="grid gap-4">
          {i.summary && <p className="text-[14px]">{i.summary}</p>}
          <dl>
            <ValueRow label="Status" value={humanize(i.status)} />
            <ValueRow label="Peak" value={fmt(i.peak_value)} unit="µg/m³" />
            <ValueRow label="Severity" value={humanize(i.severity)} />
            <ValueRow label="Detected" value={`${fmtDateTime(i.detected_at)} IST`} />
            <ValueRow label="Data" value={<OriginBadge origin={i.is_replay ? 'replay' : 'observed'} />} />
          </dl>
          <OpenIncident incidents={[i]} />
        </div>
      );
      break;
    }
    case 'feature': {
      const p = sel.feature.properties;
      title = p.name ?? humanize(p.kind);
      body = (
        <dl>
          <ValueRow label="Kind" value={humanize(p.kind)} />
          <ValueRow label="Source" value={p.source === 'osm' ? 'OpenStreetMap' : p.source} />
          <ValueRow label="Id" value={p.id} />
        </dl>
      );
      break;
    }
  }

  return (
    <motion.aside
      key={sel.kind + title}
      initial={{ opacity: 0, x: 16 }}
      animate={{ opacity: 1, x: 0 }}
      transition={drawer}
      aria-labelledby="drawer-title"
      data-testid="map-drawer"
      className="bg-surface absolute inset-x-0 bottom-0 z-[600] max-h-[70%] overflow-y-auto rounded-t-[18px] p-4 md:inset-x-auto md:top-0 md:right-0 md:bottom-0 md:max-h-none md:w-[380px] md:rounded-none md:p-5"
    >
      <div className="mb-4 flex items-start justify-between gap-3">
        <h2 id="drawer-title" ref={heading} tabIndex={-1} className="font-display text-[20px] leading-7 font-semibold outline-none">
          {title}
        </h2>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close details" className="-mt-1 -mr-2 shrink-0">
          <X className="size-4" aria-hidden />
        </Button>
      </div>
      {body ?? <EmptyState title="Nothing selected" />}
    </motion.aside>
  );
}
