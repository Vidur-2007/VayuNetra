// Forecast & Early Warning (C4 adds the p10–p90 chart, threshold marker and "Issue advisory"). P0: ward picker,
// forecast summary with its interval, and the episode list.
import { useMemo, useState } from 'react';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { ProvenanceChip } from '@/components/ProvenanceChip';
import { EmptyState, QueryView } from '@/components/StateViews';
import { useEpisodes, useForecast, useWards } from '@/lib/api/hooks';
import { fmt, fmtDateTime } from '@/lib/format';

export default function Forecast() {
  const wards = useWards();
  const episodes = useEpisodes();
  const [ward, setWard] = useState<string>('W-KKP-01');
  const forecast = useForecast({ kind: 'ward', id: ward, pollutant: 'pm25' });
  const names = useMemo(() => new Map(wards.data?.features.map((f) => [f.properties.id, f.properties.name])), [wards.data]);

  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader title="Forecast & Early Warning" description="Next 24 to 72 hours for a ward, with the uncertainty band and the chance of an episode." />
      <label className="mb-4 flex max-w-sm flex-col gap-1 text-[13px]">
        <span className="text-text-2">Ward</span>
        <select
          value={ward}
          onChange={(e) => setWard(e.target.value)}
          className="bg-surface border-line h-11 rounded-[6px] border px-3 text-[15px] md:h-9"
          data-testid="ward-picker"
        >
          {wards.data?.features.map((f) => (
            <option key={f.properties.id} value={f.properties.id}>
              {f.properties.name}
            </option>
          )) ?? <option value={ward}>{ward}</option>}
        </select>
      </label>
      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <section className="bg-surface rounded-[10px] p-4" aria-label="Forecast">
          <h2 className="text-[20px] leading-7 font-semibold">PM2.5 forecast</h2>
          <QueryView query={forecast} isEmpty={(f) => !f.points.length} empty={<EmptyState title="No forecast for this ward yet" />}>
            {(f) => {
              const peak = f.points.reduce((a, b) => (b.p50 > a.p50 ? b : a));
              return (
                <div className="mt-2 grid gap-2">
                  <p>
                    Peak <span className="tabular text-[22px]">{fmt(peak.p50)}</span> µg/m³ at {fmtDateTime(peak.valid_at)} IST
                    <span className="text-text-2"> · likely between <span className="tabular">{fmt(peak.p10)}–{fmt(peak.p90)}</span> µg/m³</span>
                  </p>
                  <p className="text-text-2 text-[13px]">
                    {f.points.length} hourly points · model {f.model_version} · issued {fmtDateTime(f.issued_at)} IST
                  </p>
                  <ProvenanceChip p={f.provenance} className="justify-self-start" />
                </div>
              );
            }}
          </QueryView>
        </section>
        <section className="bg-surface rounded-[10px] p-4" aria-label="Episodes">
          <h2 className="text-[20px] leading-7 font-semibold">Episode risk</h2>
          <QueryView query={episodes} isEmpty={(d) => !d.length} empty={<EmptyState title="No episode expected" body="No ward is forecast to cross NAQI 200." />}>
            {(eps) => (
              <ul className="mt-2 grid gap-2" data-testid="episode-list">
                {eps.map((e) => (
                  <li key={`${e.ward_id}-${e.start_at}`} className="flex items-baseline justify-between gap-3 text-[14px]">
                    <button type="button" className="hover:text-accent truncate text-left" onClick={() => setWard(e.ward_id)}>
                      {names.get(e.ward_id) ?? e.ward_id}
                    </button>
                    <span className="tabular text-text-2 shrink-0 text-[13px]">
                      {Math.round(e.probability * 100)} % · {e.graded_stage ? `stage ${e.graded_stage}` : 'no stage'}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </QueryView>
        </section>
      </div>
    </PageTransition>
  );
}
