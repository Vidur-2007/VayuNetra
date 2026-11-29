#!/usr/bin/env node
// Copies Part A and Part B fixtures (read-only, via `git show`) into src/mocks/fixtures so C's mocks
// match what A's and B's dev servers return. Run from apps/authority: `npm run sync:fixtures`.
//
// B's stub fixtures use short ward ids (`kukatpally`) while A uses `W-KKP-01`; C's mocks need one id space,
// so B's ward ids are remapped onto A's (logged in docs/contract-notes/C.md).
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const A = process.env.A_REF ?? 'origin/feat/data-ai';
const B = process.env.B_REF ?? 'origin/feat/intel';
const OUT = path.resolve(import.meta.dirname, '../src/mocks/fixtures');
const STREAMS = path.resolve(import.meta.dirname, '../src/mocks/streams');

const WARD_MAP = {
  kukatpally: 'W-KKP-01',
  sanathnagar: 'W-KKP-03',
  malkajgiri: 'W-SEC-04',
  uppal: 'W-LBN-04',
};
const STATION_MAP = { sanathnagar_tspcb: 'st-sanathnagar' };
const WARD_KEYS = new Set(['ward_id', 'treated_ward', 'control_ward']);

const show = (ref, file) => JSON.parse(execFileSync('git', ['show', `${ref}:${file}`], { encoding: 'utf8', maxBuffer: 64 << 20 }));

function remap(v, key) {
  if (Array.isArray(v)) return v.map((x) => remap(x, key === 'ward_ids' ? 'ward_id' : key === 'station_ids' ? 'station_id' : undefined));
  if (v && typeof v === 'object') {
    const out = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, remap(x, k)]));
    if (out.kind === 'ward' && typeof out.id === 'string') out.id = WARD_MAP[out.id] ?? out.id; // Forecast.target
    return out;
  }
  if (typeof v === 'string' && WARD_KEYS.has(key)) return WARD_MAP[v] ?? v;
  if (typeof v === 'string' && key === 'station_id') return STATION_MAP[v] ?? v;
  return v;
}

mkdirSync(OUT, { recursive: true });
mkdirSync(STREAMS, { recursive: true });
const write = (name, data) => writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(data));

// ---- Part A (data)
for (const f of ['wards', 'stations', 'air_now', 'air_wards', 'grid', 'wind_field', 'fires', 'weather_now', 'series', 'hotspots', 'forecasts', 'episodes', 'events', 'metrics', 'sources', 'meta']) {
  write(`a_${f}`, show(A, `data/fixtures/${f}.json`));
}
write('a_replay_episodes', show(A, 'data/replay/episodes.json'));
for (const kind of ['roads_major', 'industrial', 'construction', 'school', 'hospital']) {
  // 4 decimals ≈ 11 m: plenty for a city map layer, and keeps the lazy mock chunk small.
  const fc = show(A, `data/geo/features/${kind}.geojson`);
  const round = (c) => (typeof c === 'number' ? Math.round(c * 1e4) / 1e4 : c.map(round));
  for (const f of fc.features) if (f.geometry) f.geometry.coordinates = round(f.geometry.coordinates);
  write(`a_features_${kind}`, fc);
}

// ---- Part B (intel)
const bApi = (f) => remap(show(B, `services/intel/fixtures/api/${f}.json`));
const investigations = bApi('investigations');
for (const f of ['incidents', 'actions', 'alerts', 'assignments', 'brief', 'citizen_reports', 'intel_metrics', 'scenario', 'verifications', 'report_template', 'reporter_steps', 'pollution_event']) {
  write(`b_${f}`, bApi(f));
}
write('b_investigations', investigations.map((i) => ({ ...i, steps: [] })));

// ---- Recorded investigation streams (JSON lines: { delay_ms, step }) replayed by src/mocks/streams.ts
const PACE = { step_started: 650, tool_called: 550, finding: 1100, hypothesis_ranked: 1600, verifier_decision: 1300, awaiting_approval: 900, report_ready: 1200, run_finished: 600, run_failed: 600 };
function toJsonl(steps) {
  return steps
    .map((step) => {
      const delay = step.kind === 'tool_result' ? Math.min(2400, Math.max(450, (step.ms ?? 200) * 4)) : (PACE[step.kind] ?? 600);
      return JSON.stringify({ delay_ms: delay, step });
    })
    .join('\n') + '\n';
}
for (const inv of investigations) writeFileSync(path.join(STREAMS, `${inv.id}.jsonl`), toJsonl(inv.steps));
writeFileSync(path.join(STREAMS, 'reporter.jsonl'), toJsonl(bApi('reporter_steps')));

console.log(`fixtures from ${A} and ${B} → ${path.relative(process.cwd(), OUT)}`);
