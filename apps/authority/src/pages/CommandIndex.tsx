// /incident without an id: pick an investigation (or wait for one: they start on their own).
import { Link } from 'react-router';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, QueryView } from '@/components/StateViews';
import { useIncidents, useWardName } from '@/lib/api/hooks';
import { ageLabel, fmt, humanize } from '@/lib/format';
import { POLLUTANT_LABEL } from '@/lib/naqi';

export default function CommandIndex() {
  const incidents = useIncidents();
  const wardName = useWardName();
  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader title="Agent Command Center" description="Follow an investigation as the agents gather evidence, rank probable sources and wait for your approval." />
      <QueryView
        query={incidents}
        isEmpty={(d) => !d.some((i) => i.investigation_id)}
        empty={<EmptyState title="No investigation yet" body="An investigation starts on its own when a pollution spike is detected. It will appear here and as a notification." />}
      >
        {(data) => (
          <ul className="grid gap-2" data-testid="investigation-list">
            {data
              .filter((i) => i.investigation_id)
              .map((i) => (
                <li key={i.id}>
                  <Link to={`/incident/${i.id}`} className="bg-surface hover:bg-surface-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 rounded-[10px] px-4 py-3 transition-colors">
                    <span className="font-medium">
                      {POLLUTANT_LABEL[i.pollutant]} {i.kind} · {wardName(i.ward_id)}
                    </span>
                    <span className="tabular text-text-2 text-[13px]">peak {fmt(i.peak_value)} µg/m³</span>
                    <span className="text-text-2 text-[13px]">{humanize(i.status)}</span>
                    <span className="text-text-2 ml-auto text-[13px]">
                      {i.is_replay ? '⟲ Replay · ' : ''}
                      {ageLabel(i.detected_at)}
                    </span>
                  </Link>
                </li>
              ))}
          </ul>
        )}
      </QueryView>
    </PageTransition>
  );
}
