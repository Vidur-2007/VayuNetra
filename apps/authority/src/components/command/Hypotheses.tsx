// Hypotheses (C3): the leading hypothesis card + alternatives. Shown only after `hypothesis_ranked` arrives.
// Contribution is always a range (RangeBar), with strength and the evidence for, against and missing (§2.4).
import { motion } from 'motion/react';
import type { Evidence, Hypothesis } from '@/contract/types';
import { OriginBadge } from '@/components/OriginBadge';
import { RangeBar } from '@/components/RangeBar';
import { fmtValue, humanize, unitLabel } from '@/lib/format';
import { SOURCE_LABEL, STRENGTH } from '@/lib/sources';
import { cn } from '@/lib/utils';

function EvidenceItem({ id, ev, mark, focused, onFocus }: { id: string; ev?: Evidence; mark: '✓' | '✗'; focused: boolean; onFocus: (id: string) => void }) {
  const placed = ev?.lat !== undefined && ev?.lng !== undefined;
  return (
    <li>
      <button
        type="button"
        onClick={() => onFocus(id)}
        aria-pressed={focused}
        data-testid={`evidence-${id}`}
        className={cn('hover:bg-surface-2 grid w-full grid-cols-[1.25rem_1fr] gap-x-2 rounded-[10px] px-2 py-1.5 text-left text-[13px] leading-5 transition-colors', focused && 'bg-surface-2')}
      >
        <span aria-label={mark === '✓' ? 'supports' : 'contradicts'}>{mark}</span>
        <span className="min-w-0">
          <span>{ev?.summary ?? id}</span>
          <span className="text-text-2 mt-0.5 flex flex-wrap items-center gap-x-2 text-[12px]">
            <span className="tabular">{id}</span>
            {ev && <span>{humanize(ev.kind)}</span>}
            {ev?.value !== undefined && (
              <span className="tabular">
                {fmtValue(ev.value)} {unitLabel(ev.unit)}
              </span>
            )}
            {ev && <OriginBadge origin={ev.provenance.origin} simulated={ev.provenance.is_simulated} />}
            {placed && <span>· on map</span>}
          </span>
        </span>
      </button>
    </li>
  );
}

interface Props {
  hypotheses: Hypothesis[];
  evidence: Map<string, Evidence>;
  focused: string | null;
  onFocus: (id: string) => void;
}

export function Hypotheses({ hypotheses, evidence, focused, onFocus }: Props) {
  const sorted = [...hypotheses].sort((a, b) => a.rank - b.rank);
  const [lead, ...alts] = sorted;
  if (!lead) return null;
  const s = STRENGTH[lead.strength];
  return (
    <div className="grid gap-4">
      <motion.article
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
        className="bg-surface-2 rounded-[18px] p-4 md:p-5"
        data-testid="leading-hypothesis"
        aria-labelledby="lead-title"
      >
        <p className="text-text-2 text-[13px]">Leading hypothesis</p>
        <div className="mt-1 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 id="lead-title" className="font-display text-[22px] leading-7 font-semibold">
            {SOURCE_LABEL[lead.source]}
          </h3>
          <span className="text-[13px]" data-testid="lead-strength">
            <span aria-hidden className="tabular mr-1.5">
              {s.dots}
            </span>
            {s.word} strength
          </span>
        </div>
        <div className="mt-3">
          <p className="text-text-2 mb-1 text-[13px]">Evidence-weighted contribution</p>
          <RangeBar low={lead.contribution_low} high={lead.contribution_high} emphasis label={SOURCE_LABEL[lead.source]} />
        </div>
        {lead.explanation && (
          <p className="mt-4 text-[14px] leading-6">
            <span className="text-ai mr-2 text-[12px]">AI-written summary</span>
            {lead.explanation}
          </p>
        )}
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <section aria-label="Evidence for">
            <h4 className="text-[13px] font-medium">Evidence for</h4>
            <ul className="mt-1 grid gap-0.5">
              {lead.evidence_for.map((id) => (
                <EvidenceItem key={id} id={id} ev={evidence.get(id)} mark="✓" focused={focused === id} onFocus={onFocus} />
              ))}
            </ul>
          </section>
          <section aria-label="Evidence against and missing">
            <h4 className="text-[13px] font-medium">Evidence against</h4>
            {lead.evidence_against.length ? (
              <ul className="mt-1 grid gap-0.5">
                {lead.evidence_against.map((id) => (
                  <EvidenceItem key={id} id={id} ev={evidence.get(id)} mark="✗" focused={focused === id} onFocus={onFocus} />
                ))}
              </ul>
            ) : (
              <p className="text-text-2 mt-1 px-2 text-[13px]">None found.</p>
            )}
            <h4 className="mt-3 text-[13px] font-medium">Missing evidence</h4>
            {lead.missing.length ? (
              <ul className="text-text-2 mt-1 grid gap-1 px-2 text-[13px]">
                {lead.missing.map((m) => (
                  <li key={m}>? {m}</li>
                ))}
              </ul>
            ) : (
              <p className="text-text-2 mt-1 px-2 text-[13px]">Nothing listed.</p>
            )}
          </section>
        </div>
      </motion.article>

      {alts.length > 0 && (
        <section aria-label="Alternative hypotheses" data-testid="alternatives">
          <h3 className="text-[14px] font-medium">Alternatives</h3>
          <ul className="mt-1">
            {alts.map((h) => (
              <li key={h.source} className="border-line grid gap-x-4 gap-y-1 border-b py-2.5 last:border-0 md:grid-cols-[12rem_1fr_13rem] md:items-center">
                <span className="text-[14px]">
                  <span className="tabular text-text-2 mr-2">{h.rank}</span>
                  {SOURCE_LABEL[h.source]}
                </span>
                <RangeBar low={h.contribution_low} high={h.contribution_high} label={SOURCE_LABEL[h.source]} />
                <span className="text-text-2 text-[13px] md:text-right">
                  <span aria-hidden className="mr-1">
                    {STRENGTH[h.strength].dots}
                  </span>
                  {STRENGTH[h.strength].word} · {h.evidence_for.length} for · {h.evidence_against.length} against
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
