// Agent graph state (C3) — a pure function of the AgentSteps received so far (master §6.1).
// A node or edge changes state ONLY because a step arrived: nothing is inferred from time or from the
// investigation document, so the graph can never run ahead of the SSE stream (§12.7).
import type { AgentStep } from '@/contract/types';

export type NodeState = 'idle' | 'running' | 'waiting' | 'done' | 'failed';

export interface AgentDef {
  id: string;
  label: string;
  /** Position in the §6.1 sequence; stage 3 holds the three parallel agents. */
  stage: number;
  role: string;
}

export const AGENTS: AgentDef[] = [
  { id: 'supervisor', label: 'Supervisor', stage: 0, role: 'Plans and routes the run' },
  { id: 'data_agent', label: 'Data', stage: 1, role: 'Readings, weather and fires for the place and time' },
  { id: 'sensor_validation', label: 'Sensor check', stage: 2, role: 'Real event or sensor fault' },
  { id: 'weather_transport', label: 'Weather', stage: 3, role: 'Calm, inversion, back-trajectory' },
  { id: 'source_attribution', label: 'Attribution', stage: 3, role: 'Evidence fusion and source ranking' },
  { id: 'forecast_agent', label: 'Forecast', stage: 3, role: 'Forecast and episode risk' },
  { id: 'mitigation_agent', label: 'Mitigation', stage: 4, role: 'Scenarios and budget optimiser' },
  { id: 'verifier', label: 'Verifier', stage: 5, role: 'Every claim cites evidence' },
  { id: 'human_approval', label: 'Your approval', stage: 6, role: 'Nothing goes out without it' },
  { id: 'reporter', label: 'Reporter', stage: 7, role: 'Action plan and alerts in en/hi/te' },
];
const BY_ID = new Map(AGENTS.map((a) => [a.id, a]));

export interface EdgeDef {
  from: string;
  to: string;
  /** Verifier → attribution when evidence is insufficient (max 2 loops). */
  loop?: boolean;
}

export const EDGES: EdgeDef[] = [
  { from: 'supervisor', to: 'data_agent' },
  { from: 'data_agent', to: 'sensor_validation' },
  { from: 'sensor_validation', to: 'weather_transport' },
  { from: 'sensor_validation', to: 'source_attribution' },
  { from: 'sensor_validation', to: 'forecast_agent' },
  { from: 'weather_transport', to: 'mitigation_agent' },
  { from: 'source_attribution', to: 'mitigation_agent' },
  { from: 'forecast_agent', to: 'mitigation_agent' },
  { from: 'mitigation_agent', to: 'verifier' },
  { from: 'verifier', to: 'human_approval' },
  { from: 'human_approval', to: 'reporter' },
  { from: 'verifier', to: 'source_attribution', loop: true },
];
export const edgeKey = (e: EdgeDef) => `${e.from}>${e.to}`;

export interface NodeInfo {
  state: NodeState;
  /** seq of the step that last changed this node's state (for tests: never ahead of the stream). */
  since: number;
  tools: number;
  lastTool?: string;
  lastMs?: number;
}

export interface GraphState {
  nodes: Record<string, NodeInfo>;
  /** Edge key → seq at which it lit up. */
  edges: Record<string, number>;
  /** Highest seq applied. */
  seq: number;
  finished: boolean;
  failed: boolean;
  loops: number;
}

export function emptyGraph(): GraphState {
  return {
    nodes: Object.fromEntries(AGENTS.map((a) => [a.id, { state: 'idle', since: 0, tools: 0 }])),
    edges: {},
    seq: 0,
    finished: false,
    failed: false,
    loops: 0,
  };
}

const isActive = (s: NodeState) => s === 'running' || s === 'waiting';

/** Apply one step. Pure: returns a new state. */
export function applyStep(prev: GraphState, step: AgentStep): GraphState {
  const g: GraphState = { ...prev, nodes: { ...prev.nodes }, edges: { ...prev.edges }, seq: Math.max(prev.seq, step.seq) };
  const def = BY_ID.get(step.agent);
  const set = (id: string, state: NodeState) => (g.nodes[id] = { ...g.nodes[id], state, since: step.seq });

  /** A node becomes active: earlier-stage active nodes are done, and edges from started predecessors light up. */
  const start = (id: string, state: NodeState) => {
    const d = BY_ID.get(id)!;
    for (const a of AGENTS) if (a.stage < d.stage && isActive(g.nodes[a.id].state)) set(a.id, 'done');
    for (const e of EDGES)
      if (e.to === id && !e.loop && g.nodes[e.from].state !== 'idle' && g.edges[edgeKey(e)] === undefined) g.edges[edgeKey(e)] = step.seq;
    set(id, state);
  };

  if (step.kind === 'run_finished') {
    for (const a of AGENTS) if (isActive(g.nodes[a.id].state)) set(a.id, 'done');
    g.finished = true;
    return g;
  }
  if (!def) return g;

  switch (step.kind) {
    case 'step_started':
      // A restart after a verifier loop: stage-3 agents run again.
      start(def.id, 'running');
      break;
    case 'awaiting_approval':
      start(def.id, 'waiting');
      break;
    case 'run_failed':
      set(def.id, 'failed');
      g.failed = true;
      break;
    case 'verifier_decision': {
      if (g.nodes[def.id].state === 'idle') start(def.id, 'running');
      const out = (step.output ?? {}) as { ok?: boolean };
      if (out.ok === false) {
        g.loops += 1;
        g.edges['verifier>source_attribution'] = step.seq;
      }
      break;
    }
    default:
      // tool_called / tool_result / finding / hypothesis_ranked / report_ready: the node is (at least) running.
      if (g.nodes[def.id].state === 'idle') start(def.id, 'running');
      if (step.kind === 'tool_called') g.nodes[def.id] = { ...g.nodes[def.id], tools: g.nodes[def.id].tools + 1, lastTool: step.tool };
      if (step.kind === 'tool_result') {
        g.nodes[def.id] = { ...g.nodes[def.id], lastMs: step.ms };
        if (step.ok === false) set(def.id, 'failed');
      }
  }
  return g;
}

export const reduceSteps = (steps: AgentStep[]) => steps.reduce(applyStep, emptyGraph());
