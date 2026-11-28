// Incident Command (C7 adds the board, drawer, verification and exports). P0: incidents by status with the
// progress rail stage (Zeigarnik, §12.3).
import { Link } from 'react-router';
import type { Incident, IncidentStatus } from '@/contract/types';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, QueryView } from '@/components/StateViews';
import { useIncidents, useWardName } from '@/lib/api/hooks';
import { ageLabel, fmt, humanize } from '@/lib/format';
import { POLLUTANT_LABEL } from '@/lib/naqi';
import { cn } from '@/lib/utils';

const RAIL = ['Detected', 'Investigated', 'Approved', 'Acting', 'Verified'] as const;
const STAGE: Record<IncidentStatus, number> = {
  detected: 0,
  investigating: 0,
  awaiting_approval: 1,
  action_assigned: 3,
  verifying: 3,
  closed: 4,
  dismissed: -1,
};

function Rail({ status }: { status: IncidentStatus }) {
  const stage = STAGE[status];
  if (stage < 0) return <span className="text-text-2 text-[13px]">Dismissed</span>;
  return (
    <ol className="flex items-center gap-1" aria-label={`Progress: ${RAIL[stage]}`}>
      {RAIL.map((r, i) => (
        <li key={r} title={r} className={cn('h-1.5 w-6 rounded-[2px]', i <= stage ? 'bg-text' : 'bg-line')}>
          <span className="sr-only">
            {r}
            {i <= stage ? ' done' : ''}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Row({ i }: { i: Incident }) {
  const wardName = useWardName();
  return (
    <li>
      <Link to={`/incident/${i.id}`} className="bg-surface hover:bg-surface-2 grid gap-2 rounded-[10px] px-4 py-3 transition-colors md:grid-cols-[1fr_auto_auto] md:items-center md:gap-6">
        <span className="min-w-0">
          <span className="block truncate font-medium">
            {POLLUTANT_LABEL[i.pollutant]} {i.kind} · {wardName(i.ward_id)}
          </span>
          {i.summary && <span className="text-text-2 line-clamp-1 text-[13px]">{i.summary}</span>}
        </span>
        <Rail status={i.status} />
        <span className="text-text-2 text-[13px] whitespace-nowrap">
          <span className="tabular">{fmt(i.peak_value)}</span> µg/m³ · {i.is_replay ? '⟲ Replay · ' : ''}
          {ageLabel(i.detected_at)}
        </span>
      </Link>
    </li>
  );
}

export default function Incidents() {
  const incidents = useIncidents();
  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader title="Incident Command" description="Every incident from detection to verified improvement." />
      <QueryView query={incidents} isEmpty={(d) => !d.length} empty={<EmptyState title="No incidents" body="Incidents open on their own when the anomaly engine detects a spike." />}>
        {(rows) => {
          const groups = new Map<string, Incident[]>();
          for (const r of rows) groups.set(r.status, [...(groups.get(r.status) ?? []), r]);
          return (
            <div className="grid gap-6" data-testid="incident-groups">
              {[...groups].map(([status, items]) => (
                <section key={status} aria-label={humanize(status)}>
                  <h2 className="mb-2 text-[20px] leading-7 font-semibold">
                    {humanize(status)} <span className="tabular text-text-2 text-[15px] font-normal">{items.length}</span>
                  </h2>
                  <ul className="grid gap-2">
                    {items.map((i) => (
                      <Row key={i.id} i={i} />
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          );
        }}
      </QueryView>
    </PageTransition>
  );
}
