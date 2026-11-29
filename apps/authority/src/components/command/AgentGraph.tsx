// Agent graph (C3): the §6.1 pipeline as an SVG. Node and edge states come only from `reduceSteps(received)`.
// Edges draw in once when their event arrives (240 ms); nothing loops (§12.7).
import { motion } from 'motion/react';
import { AGENTS, EDGES, edgeKey, type GraphState, type NodeState } from '@/lib/agentGraph';
import { cn } from '@/lib/utils';

const W = 360;
const H = 588;
const NODE_H = 46;
const POS: Record<string, { x: number; y: number; w: number }> = {
  supervisor: { x: 180, y: 12, w: 168 },
  data_agent: { x: 180, y: 84, w: 168 },
  sensor_validation: { x: 180, y: 156, w: 168 },
  weather_transport: { x: 62, y: 240, w: 110 },
  source_attribution: { x: 180, y: 240, w: 110 },
  forecast_agent: { x: 298, y: 240, w: 110 },
  mitigation_agent: { x: 180, y: 324, w: 168 },
  verifier: { x: 180, y: 396, w: 168 },
  human_approval: { x: 180, y: 468, w: 168 },
  reporter: { x: 180, y: 540, w: 168 },
};

const STATE_WORD: Record<NodeState, string> = {
  idle: 'Not started',
  running: 'Running',
  waiting: 'Waiting for you',
  done: 'Done',
  failed: 'Failed',
};
const STATE_GLYPH: Record<NodeState, string> = { idle: '○', running: '◐', waiting: '◇', done: '✓', failed: '✗' };

function edgePath(from: string, to: string, loop?: boolean) {
  const a = POS[from];
  const b = POS[to];
  if (loop) {
    // Verifier's left side back up to attribution's bottom (insufficient evidence → re-run).
    const sx = a.x - a.w / 2;
    const sy = a.y + NODE_H / 2;
    const ex = b.x - 20;
    const ey = b.y + NODE_H;
    return `M${sx},${sy} C${sx - 40},${sy} ${ex - 30},${ey + 50} ${ex},${ey}`;
  }
  const sx = a.x;
  const sy = a.y + NODE_H;
  const ex = b.x;
  const ey = b.y;
  const my = (sy + ey) / 2;
  return `M${sx},${sy} C${sx},${my} ${ex},${my} ${ex},${ey}`;
}

interface Props {
  graph: GraphState;
  selected: string | null;
  onSelect: (id: string | null) => void;
}

export function AgentGraph({ graph, selected, onSelect }: Props) {
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="vn-graph h-auto w-full max-w-[420px]"
      role="group"
      aria-label="Agent graph"
      data-testid="agent-graph"
      data-seq={graph.seq}
    >
      <g fill="none" strokeWidth={1.5}>
        {EDGES.map((e) => {
          const lit = graph.edges[edgeKey(e)];
          const d = edgePath(e.from, e.to, e.loop);
          return (
            <g key={edgeKey(e)} data-testid={`agent-edge-${edgeKey(e)}`} data-lit={lit !== undefined ? lit : undefined}>
              <path d={d} stroke="var(--line)" strokeDasharray={e.loop ? '4 4' : undefined} />
              {lit !== undefined && (
                <motion.path
                  key={lit}
                  d={d}
                  stroke="var(--text-2)"
                  strokeDasharray={e.loop ? '4 4' : undefined}
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: 1 }}
                  transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                />
              )}
            </g>
          );
        })}
      </g>
      {AGENTS.map((a) => {
        const p = POS[a.id];
        const n = graph.nodes[a.id];
        const x = p.x - p.w / 2;
        const isSel = selected === a.id;
        const sub = n.state === 'running' && n.lastTool ? n.lastTool : STATE_WORD[n.state];
        return (
          <g
            key={a.id}
            transform={`translate(${x},${p.y})`}
            role="button"
            tabIndex={0}
            aria-pressed={isSel}
            aria-label={`${a.label}: ${STATE_WORD[n.state]}. ${a.role}. ${n.tools} tool calls.`}
            data-testid={`agent-node-${a.id}`}
            data-state={n.state}
            data-since={n.since}
            className="cursor-pointer outline-none [&:focus-visible>rect]:stroke-[var(--accent)]"
            onClick={() => onSelect(isSel ? null : a.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onSelect(isSel ? null : a.id);
              }
            }}
          >
            <title>{a.role}</title>
            <rect
              width={p.w}
              height={NODE_H}
              rx={6}
              className="transition-[fill,stroke] duration-200 ease-out"
              fill={n.state === 'idle' ? 'var(--surface)' : 'var(--surface-2)'}
              stroke={n.state === 'waiting' ? 'var(--accent)' : n.state === 'idle' ? 'var(--line)' : isSel || n.state === 'running' || n.state === 'failed' ? 'var(--text)' : 'transparent'}
              strokeWidth={isSel || n.state === 'running' || n.state === 'waiting' ? 1.5 : 1}
              strokeDasharray={n.state === 'waiting' ? '4 3' : undefined}
            />
            <text x={12} y={19} className={cn('lbl font-medium', n.state === 'idle' ? 'fill-text-2' : 'fill-text')}>
              {a.label}
            </text>
            <text x={12} y={36} className={cn('sub', n.state === 'waiting' ? 'fill-accent' : 'fill-text-2')}>
              {STATE_GLYPH[n.state]} {sub.length > 16 && p.w < 140 ? `${sub.slice(0, 13)}…` : sub}
            </text>
            {n.tools > 0 && (
              <text x={p.w - 10} y={19} textAnchor="end" className="fill-text-2 tabular sub">
                {n.tools}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
