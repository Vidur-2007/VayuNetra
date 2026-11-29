// Incident Command (C7): board by status with the progress rail, a drawer per incident (timeline, assignments,
// citizen reports, verification, close/reopen, PDF), today's brief, and an Excel export of the board.
// Bright moment: the verified-improvement card (in the drawer).
import { useMemo } from 'react';
import { useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import type { Incident } from '@/contract/types';
import { IncidentDrawer } from '@/components/incidents/IncidentDrawer';
import { ProgressRail } from '@/components/incidents/ProgressRail';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, ErrorState, QueryView } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { errorMessage } from '@/lib/api/client';
import { useBrief, useIncidents, useWardName } from '@/lib/api/hooks';
import { replayRef, useReplayNow } from '@/lib/clock';
import { exportIncidentsXlsx } from '@/lib/export';
import { ageLabel, fmt } from '@/lib/format';
import { Markdown } from '@/lib/markdown';
import { POLLUTANT_LABEL } from '@/lib/naqi';

const COLUMNS: { id: string; title: string; statuses: Incident['status'][] }[] = [
  { id: 'new', title: 'Detected', statuses: ['detected', 'investigating'] },
  { id: 'approval', title: 'Awaiting approval', statuses: ['awaiting_approval'] },
  { id: 'acting', title: 'Acting', statuses: ['action_assigned', 'verifying'] },
  { id: 'closed', title: 'Closed', statuses: ['closed'] },
  { id: 'dismissed', title: 'Dismissed', statuses: ['dismissed'] },
];

function Card({ i, onOpen }: { i: Incident; onOpen: () => void }) {
  const wardName = useWardName();
  const replayNow = useReplayNow();
  return (
    <li>
      <button type="button" onClick={onOpen} className="bg-surface hover:bg-surface-2 grid w-full gap-2 rounded-[10px] p-3 text-left transition-colors" data-testid={`incident-card-${i.id}`}>
        <span className="font-medium">
          {POLLUTANT_LABEL[i.pollutant]} {i.kind} · {wardName(i.ward_id)}
        </span>
        {i.summary && <span className="text-text-2 line-clamp-2 text-[13px] leading-5">{i.summary}</span>}
        <ProgressRail status={i.status} />
        <span className="text-text-2 text-[12px]">
          <span className="tabular">{fmt(i.peak_value)}</span> µg/m³ · {i.severity} · {i.is_replay ? '⟲ Replay · ' : ''}
          {ageLabel(i.detected_at, replayRef(i.detected_at, replayNow))}
        </span>
      </button>
    </li>
  );
}

function Brief() {
  const brief = useBrief();
  return (
    <details className="bg-surface rounded-[10px] p-4" data-testid="brief">
      <summary className="flex min-h-9 cursor-pointer items-center text-[16px] font-semibold">Today's brief</summary>
      <div className="mt-2">
        {brief.isPending ? (
          <Skeleton className="h-24" />
        ) : brief.isError ? (
          <ErrorState error={brief.error} onRetry={() => void brief.refetch()} title="Could not load today's brief" />
        ) : (
          <>
            <p className="text-ai text-[12px]">Drafted by the reporter agent · numbers from the engines</p>
            <Markdown source={brief.data.markdown} className="mt-2 grid max-w-prose gap-2 text-[14px] leading-6" />
          </>
        )}
      </div>
    </details>
  );
}

export default function Incidents() {
  const { t } = useTranslation();
  const incidents = useIncidents();
  const wardName = useWardName();
  const [params, setParams] = useSearchParams();
  const open = params.get('id');
  const setOpen = (id: string | null) => setParams(id ? { id } : {}, { replace: true });
  const byCol = useMemo(() => COLUMNS.map((c) => ({ ...c, items: (incidents.data ?? []).filter((i) => c.statuses.includes(i.status)) })), [incidents.data]);

  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader
        title={t('page.incidents')}
        description={t('page.incidents_desc')}
        actions={
          <Button
            variant="outline"
            disabled={!incidents.data?.length}
            data-testid="export-xlsx"
            onClick={() => void exportIncidentsXlsx(incidents.data ?? [], wardName).catch((e) => toast('Excel export failed', { description: errorMessage(e) }))}
          >
            {t('action.export_excel')}
          </Button>
        }
      />
      <div className="grid gap-4">
        <Brief />
        <QueryView
          query={incidents}
          loading={
            <div className="grid gap-3 lg:grid-cols-5" data-testid="state-loading">
              {COLUMNS.map((c) => (
                <Skeleton key={c.id} className="h-40" />
              ))}
            </div>
          }
          isEmpty={(d) => !d.length}
          empty={<EmptyState title="No incidents" body="Incidents open on their own when the anomaly engine detects a spike." />}
        >
          {() => (
            <div className="grid gap-4 lg:grid-cols-5" data-testid="board">
              {byCol.map((c) => (
                <section key={c.id} aria-labelledby={`col-${c.id}`} className="min-w-0" data-testid={`column-${c.id}`}>
                  <h2 id={`col-${c.id}`} className="mb-2 flex items-baseline justify-between text-[15px] font-semibold">
                    {c.title}
                    <span className="tabular text-text-2 text-[13px] font-normal">{c.items.length}</span>
                  </h2>
                  {c.items.length ? (
                    <ul className="grid gap-2">
                      {c.items.map((i) => (
                        <Card key={i.id} i={i} onOpen={() => setOpen(i.id)} />
                      ))}
                    </ul>
                  ) : (
                    <p className="text-text-2 px-1 py-2 text-[13px]">None</p>
                  )}
                </section>
              ))}
            </div>
          )}
        </QueryView>
      </div>
      <IncidentDrawer id={open} onClose={() => setOpen(null)} />
    </PageTransition>
  );
}
