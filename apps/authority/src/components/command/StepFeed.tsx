// Live feed of tool calls and findings (C3). Each row appears when its SSE step arrives; JSON is collapsible.
import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import type { AgentStep, Evidence, SourceCategory } from '@/contract/types';
import { AGENTS } from '@/lib/agentGraph';
import { fmtTime, humanize } from '@/lib/format';
import { stepReveal } from '@/lib/motion';
import { SOURCE_LABEL } from '@/lib/sources';
import { cn } from '@/lib/utils';

const LABEL = new Map(AGENTS.map((a) => [a.id, a.label]));

/** B's verifier lists rejected hypotheses in `rejected[]` (source ids or objects with `source`). */
export function rejectedSources(o: Record<string, unknown>): string[] {
  const r = Array.isArray(o.rejected) ? o.rejected : [];
  return r
    .map((x) => (typeof x === 'string' ? x : typeof x === 'object' && x && 'source' in x ? String((x as { source: unknown }).source) : ''))
    .filter(Boolean)
    .map((src) => SOURCE_LABEL[src as SourceCategory] ?? humanize(src));
}

/** One plain sentence for steps that carry meaning beyond "a tool ran". */
function describe(s: AgentStep): string | null {
  const o = (s.output ?? {}) as Record<string, unknown>;
  switch (s.kind) {
    case 'step_started':
      return 'Started';
    case 'tool_called':
      return null;
    case 'finding':
      if (o.real_event === true) return 'Real event: neighbouring sensors agree';
      if (o.real_event === false) return `Not a real event${o.reason ? `: ${String(o.reason)}` : ''}`;
      return 'Finding recorded';
    case 'hypothesis_ranked': {
      const ranked = (o.ranked as SourceCategory[] | undefined) ?? (o.leading ? [o.leading as SourceCategory] : []);
      return `Sources ranked: ${ranked.map((r) => SOURCE_LABEL[r] ?? humanize(r)).join(', ')}`;
    }
    case 'verifier_decision': {
      const rejected = rejectedSources(o);
      const base = o.ok === false ? 'Evidence insufficient: sending back for more' : `Every claim cites evidence${o.checked_claims !== undefined ? ` (${o.checked_claims} checked)` : ''}`;
      return rejected.length ? `${base}. Not enough independent evidence: ${rejected.join(', ')}` : base;
    }
    case 'awaiting_approval':
      return 'Waiting for your approval';
    case 'report_ready':
      return 'Report and alerts drafted';
    case 'run_finished':
      return 'Run finished';
    case 'run_failed':
      return 'Run failed';
    default:
      return null;
  }
}

const hasData = (v: unknown) => v !== undefined && v !== null && !(typeof v === 'object' && !Object.keys(v as object).length);

/** Input / Output toggles on the row's first line; the JSON opens underneath. */
function JsonToggles({ input, output }: { input: unknown; output: unknown }) {
  const [open, setOpen] = useState<'input' | 'output' | null>(null);
  const parts = [
    ['input', input],
    ['output', output],
  ].filter(([, v]) => hasData(v)) as ['input' | 'output', unknown][];
  if (!parts.length) return null;
  return (
    <>
      <span className="ml-auto flex gap-1">
        {parts.map(([k]) => (
          <button
            key={k}
            type="button"
            aria-expanded={open === k}
            onClick={() => setOpen((o) => (o === k ? null : k))}
            className={cn('text-text-2 hover:text-text hover:bg-surface-2 min-h-11 rounded-[10px] px-2 text-[12px] md:min-h-7 md:px-1.5', open === k && 'bg-surface-2 text-text')}
          >
            {k === 'input' ? 'Input' : 'Output'} {open === k ? '▴' : '▾'}
          </button>
        ))}
      </span>
      {open && (
        <pre className="bg-bg tabular mt-1 max-h-48 w-full basis-full overflow-auto rounded-[10px] p-2 text-[12px] leading-5 whitespace-pre-wrap">
          {JSON.stringify(open === 'input' ? input : output, null, 2)}
        </pre>
      )}
    </>
  );
}

interface Props {
  steps: AgentStep[];
  filter: string | null;
  evidence: Map<string, Evidence>;
  onEvidence: (id: string) => void;
}

export function StepFeed({ steps, filter, evidence, onEvidence }: Props) {
  const box = useRef<HTMLOListElement>(null);
  const pinned = useRef(true);
  const auto = useRef(0);
  const shown = filter ? steps.filter((s) => s.agent === filter) : steps;

  // Follow new steps unless the reader has scrolled up.
  useEffect(() => {
    const el = box.current;
    if (el && pinned.current) {
      auto.current = Date.now();
      el.scrollTop = el.scrollHeight;
    }
  }, [shown.length]);

  return (
    <ol
      ref={box}
      onScroll={(e) => {
        const el = e.currentTarget;
        // Ignore the scroll events our own auto-follow causes; only the reader can unpin the feed.
        if (Date.now() - auto.current < 250) return;
        pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
      }}
      className="max-h-[36rem] overflow-y-auto pr-1"
      data-testid="step-feed"
      data-count={steps.length}
      aria-live="polite"
      aria-relevant="additions"
    >
      <AnimatePresence initial={false}>
        {shown.map((s) => {
          const text = describe(s);
          const evIds = ((s.output as { evidence?: string[] } | undefined)?.evidence ?? []).filter(Boolean);
          const important = s.kind === 'finding' || s.kind === 'hypothesis_ranked' || s.kind === 'verifier_decision' || s.kind === 'awaiting_approval';
          return (
            <motion.li
              key={s.seq}
              variants={stepReveal}
              initial="initial"
              animate="animate"
              data-kind={s.kind}
              className={cn('border-line grid grid-cols-[4.25rem_1fr] gap-x-3 border-b py-1.5 text-[13px] leading-5 last:border-0', important && 'bg-surface-2/60 -mx-2 rounded-[10px] border-0 px-2')}
            >
              <span className="tabular text-text-2 pt-px text-[12px]">{fmtTime(s.at, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
              <div className="min-w-0">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-medium">{LABEL.get(s.agent) ?? humanize(s.agent)}</span>
                  {s.tool && (
                    <span className="tabular text-text">
                      {s.kind === 'tool_called' ? '→ ' : '← '}
                      {s.tool}
                    </span>
                  )}
                  {s.ms !== undefined && <span className="tabular text-text-2">{s.ms} ms</span>}
                  {s.ok === false && <span>✗ failed</span>}
                  {s.ok === true && <span className="text-text-2" aria-label="succeeded">✓</span>}
                  <JsonToggles input={s.input} output={s.output} />
                </div>
                {text && <p className={cn(important ? 'text-text' : 'text-text-2')}>{text}</p>}
                {evIds.length > 0 && (
                  <p className="mt-1 flex flex-wrap gap-1">
                    {evIds.map((id) => {
                      const ev = evidence.get(id);
                      return (
                        <button
                          key={id}
                          type="button"
                          onClick={() => onEvidence(id)}
                          className="bg-bg hover:bg-line min-h-11 rounded-[10px] px-2 text-left text-[12px] transition-colors md:min-h-7"
                          title={ev?.summary}
                        >
                          <span className="tabular">{id}</span>
                          {ev && <span className="text-text-2"> · {humanize(ev.kind)}</span>}
                        </button>
                      );
                    })}
                  </p>
                )}
              </div>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ol>
  );
}
