// Incident drawer (C7): timeline (agent steps + human actions), assignments with deadlines, linked citizen
// reports with vision labels, verification card, close / reopen, PDF export. Primary action: Close / reopen.
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import type { AgentStep, Incident } from '@/contract/types';
import { OriginBadge } from '@/components/OriginBadge';
import { EmptyState, ErrorState, LoadingState } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet';
import { ApiRequestError, errorMessage } from '@/lib/api/client';
import { api, qk } from '@/lib/api/endpoints';
import { useActions, useIncident, useVerification, useWardName } from '@/lib/api/hooks';
import { replayRef, useReplayNow } from '@/lib/clock';
import { exportIncidentPdf } from '@/lib/export';
import { ageLabel, fmtDateTime, humanize } from '@/lib/format';
import { POLLUTANT_LABEL } from '@/lib/naqi';
import { SOURCE_LABEL } from '@/lib/sources';
import { ProgressRail } from './ProgressRail';
import { VerificationCard } from './VerificationCard';

const OPEN = ['detected', 'investigating', 'awaiting_approval', 'action_assigned', 'verifying'];

interface Milestone {
  at?: string;
  text: string;
  who: 'agents' | 'you' | 'system';
}

function milestones(inc: Incident, steps: AgentStep[]): Milestone[] {
  const out: Milestone[] = [{ at: inc.detected_at, text: `Spike detected: ${POLLUTANT_LABEL[inc.pollutant]} ${Math.round(inc.peak_value)} µg/m³`, who: 'system' }];
  const first = steps[0];
  if (first) out.push({ at: first.at, text: 'Investigation started', who: 'agents' });
  for (const s of steps) {
    const o = (s.output ?? {}) as Record<string, unknown>;
    if (s.kind === 'finding' && o.real_event === true) out.push({ at: s.at, text: 'Sensor check: a real event', who: 'agents' });
    if (s.kind === 'finding' && o.real_event === false) out.push({ at: s.at, text: `Sensor check: not a real event${o.reason ? ` (${String(o.reason)})` : ''}`, who: 'agents' });
    if (s.kind === 'hypothesis_ranked') out.push({ at: s.at, text: `Sources ranked, leading: ${SOURCE_LABEL[o.leading as keyof typeof SOURCE_LABEL] ?? String(o.leading ?? '')}`, who: 'agents' });
    if (s.kind === 'verifier_decision') out.push({ at: s.at, text: o.ok === false ? 'Verifier asked for more evidence' : 'Verifier: every claim cites evidence', who: 'agents' });
    if (s.kind === 'awaiting_approval') out.push({ at: s.at, text: 'Findings waiting for approval', who: 'agents' });
    if (s.agent === 'reporter' && s.kind === 'step_started') out.push({ at: s.at, text: 'Portfolio approved and actions assigned', who: 'you' });
    if (s.kind === 'report_ready') out.push({ at: s.at, text: 'Action plan and citizen alerts drafted', who: 'agents' });
  }
  if (inc.status === 'closed') out.push({ text: 'Incident closed', who: 'you' });
  if (inc.status === 'dismissed') out.push({ text: 'Incident dismissed', who: 'you' });
  return out;
}

export function IncidentDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-[min(560px,100%)] p-0" data-testid="incident-drawer">
        {id && <Body id={id} />}
      </SheetContent>
    </Sheet>
  );
}

function Body({ id }: { id: string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const incident = useIncident(id);
  const verification = useVerification(id);
  const actions = useActions();
  const wardName = useWardName();
  const replayNow = useReplayNow();
  const assignments = useQuery({ queryKey: qk.assignments(id), queryFn: ({ signal }) => api.assignments(id, signal) });
  const reports = useQuery({ queryKey: qk.incidentReports(id), queryFn: ({ signal }) => api.reportsForIncident(id, signal) });

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: qk.incident(id) });
    void qc.invalidateQueries({ queryKey: ['incidents'] });
    void qc.invalidateQueries({ queryKey: qk.verification(id) });
  };
  const close = useMutation({ mutationFn: () => api.close(id), onSuccess: () => (refresh(), toast('Incident closed')) });
  const reopen = useMutation({ mutationFn: () => api.reopen(id), onSuccess: () => (refresh(), toast('Incident reopened')) });

  if (incident.isPending) return <LoadingState className="p-6" rows={5} />;
  if (incident.isError) return <ErrorState className="p-6" error={incident.error} onRetry={() => void incident.refetch()} />;
  const inc = incident.data;
  const inv = inc.investigation;
  const isOpen = OPEN.includes(inc.status);
  const ms = milestones(inc, inv?.steps ?? []);
  const verificationMissing = verification.isError && verification.error instanceof ApiRequestError && verification.error.status === 404;
  const actionName = (aid: string) => actions.data?.find((a) => a.id === aid)?.name ?? aid;

  return (
    <div className="grid gap-5 p-5 pr-12">
      <header className="grid gap-2">
        <SheetTitle className="font-display text-[22px] leading-7 font-semibold">
          {POLLUTANT_LABEL[inc.pollutant]} {inc.kind} · {wardName(inc.ward_id)}
        </SheetTitle>
        <SheetDescription className="text-text-2 text-[13px]">
          {humanize(inc.status)} · peak <span className="tabular">{Math.round(inc.peak_value)}</span> µg/m³ · <OriginBadge origin={inc.is_replay ? 'replay' : 'observed'} /> · detected {ageLabel(inc.detected_at, replayRef(inc.detected_at, replayNow))}
        </SheetDescription>
        <ProgressRail status={inc.status} labelled />
        {inc.summary && <p className="text-[14px]">{inc.summary}</p>}
        <div className="flex flex-wrap gap-2">
          {isOpen ? (
            <Button variant="primary" onClick={() => close.mutate()} disabled={close.isPending} data-testid="close-incident">
              {close.isPending ? 'Closing…' : t('action.close_incident')}
            </Button>
          ) : (
            <Button variant="primary" onClick={() => reopen.mutate()} disabled={reopen.isPending} data-testid="reopen-incident">
              {reopen.isPending ? 'Reopening…' : t('action.reopen')}
            </Button>
          )}
          <Button asChild variant="outline">
            <Link to={`/incident/${inc.id}`}>Investigation</Link>
          </Button>
          <Button
            variant="ghost"
            data-testid="export-pdf"
            onClick={() =>
              void exportIncidentPdf({ incident: inc, wardName: wardName(inc.ward_id), investigation: inv, assignments: assignments.data ?? [], actions: actions.data ?? [], verification: verification.data }).catch((e) =>
                toast('PDF export failed', { description: errorMessage(e) }),
              )
            }
          >
            {t('action.export_pdf')}
          </Button>
        </div>
        {(close.isError || reopen.isError) && (
          <p role="alert" className="bg-surface-2 rounded-[10px] px-3 py-2 text-[13px]">
            {errorMessage(close.error ?? reopen.error)}
          </p>
        )}
      </header>

      {/* Verification: the end of the loop */}
      {verification.isPending ? (
        <LoadingState rows={2} />
      ) : verification.data ? (
        <VerificationCard v={verification.data} wardName={wardName} />
      ) : verificationMissing ? (
        <section className="bg-surface-2 rounded-[18px] p-4 text-[14px]" data-testid="verification-pending">
          <h3 className="font-medium">Verification</h3>
          <p className="text-text-2">{isOpen ? 'Appears once actions have run and post-action readings arrive. Closing the incident checks it.' : 'No post-action data for this incident.'}</p>
        </section>
      ) : (
        <ErrorState error={verification.error} onRetry={() => void verification.refetch()} title="Could not load the verification" />
      )}

      <section aria-labelledby="tl-title">
        <h3 id="tl-title" className="text-[16px] font-semibold">
          Timeline
        </h3>
        <ol className="mt-2 grid gap-2" data-testid="timeline">
          {ms.map((m, i) => (
            <li key={i} className="grid grid-cols-[1.25rem_1fr] gap-2 text-[14px]">
              <span aria-hidden className="text-text-2 pt-0.5">
                {m.who === 'you' ? '◆' : m.who === 'agents' ? '◇' : '●'}
              </span>
              <span>
                {m.text}
                <span className="text-text-2 block text-[12px]">
                  {m.who === 'you' ? 'Authority' : m.who === 'agents' ? 'Agents' : 'Anomaly engine'}
                  {m.at && <> · {fmtDateTime(m.at)} IST</>}
                </span>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="as-title">
        <h3 id="as-title" className="text-[16px] font-semibold">
          Assignments
        </h3>
        {assignments.isPending ? (
          <LoadingState rows={2} className="mt-2" />
        ) : assignments.isError ? (
          <ErrorState error={assignments.error} onRetry={() => void assignments.refetch()} />
        ) : !assignments.data.length ? (
          <p className="text-text-2 mt-1 text-[14px]">None yet. Actions are assigned when a portfolio is approved.</p>
        ) : (
          <ul className="mt-2 grid gap-2" data-testid="assignments">
            {assignments.data.map((a) => {
              const overdue = a.status !== 'done' && Date.parse(a.deadline) < (replayRef(a.deadline, replayNow) ?? Date.now());
              return (
                <li key={a.id} className="bg-surface-2 rounded-[10px] px-3 py-2 text-[14px]">
                  <span className="block">{actionName(a.action_id)}</span>
                  <span className="text-text-2 text-[12px]">
                    {a.department} · due <span className="tabular">{fmtDateTime(a.deadline)}</span> IST · {a.status === 'done' ? '✓ Done' : a.status === 'in_progress' ? '◐ In progress' : '○ Pending'}
                    {overdue && <span className="text-text"> · overdue</span>}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="cr-title">
        <h3 id="cr-title" className="text-[16px] font-semibold">
          Citizen reports
        </h3>
        {reports.isPending ? (
          <LoadingState rows={2} className="mt-2" />
        ) : reports.isError ? (
          <ErrorState error={reports.error} onRetry={() => void reports.refetch()} />
        ) : !reports.data.length ? (
          <p className="text-text-2 mt-1 text-[14px]">No citizen report is linked to this incident.</p>
        ) : (
          <ul className="mt-2 grid gap-2" data-testid="citizen-reports">
            {reports.data.map((r) => (
              <li key={r.id} className="bg-surface-2 grid grid-cols-[4rem_1fr] gap-3 rounded-[10px] p-2 text-[14px]">
                {r.photo_url ? (
                  <img src={r.photo_url} alt={`Citizen photo: ${r.kind}`} className="size-16 rounded-[10px] object-cover" loading="lazy" />
                ) : (
                  <span className="bg-bg text-text-2 grid size-16 place-items-center rounded-[10px] text-center text-[12px]">No photo</span>
                )}
                <span className="min-w-0">
                  <span className="block">
                    {humanize(r.kind)}
                    {r.text && (
                      <>
                        {' · '}
                        <span lang={r.lang}>{r.text}</span>
                      </>
                    )}
                  </span>
                  <span className="text-text-2 block text-[12px]">
                    {humanize(r.status)}
                    {r.duplicate_of ? ` of ${r.duplicate_of}` : ''} · {fmtDateTime(r.created_at)} IST
                    {r.vision && (
                      <>
                        {' · '}photo check: {humanize(r.vision.label)} <span className="tabular">({Math.round(r.vision.confidence * 100)} %)</span>
                      </>
                    )}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {!inv && <EmptyState title="No investigation" body="This incident was not investigated." />}
    </div>
  );
}
