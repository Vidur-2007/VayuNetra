# Part C · progress (Authority Platform)

Branch `feat/authority` · folder `apps/authority/` · dev server `:5174` (`/authority/`) · spec `docs/specs/02-SPEC-LAPTOP2-AUTHORITY.md`.
Status per master §14: **Working / Partial / Mocked / Not built**, checked in the running app.

## Run it

```bash
cd apps/authority
npm install
npm run dev                 # http://localhost:5174/authority/ (mock mode by default)
npm run build               # tsc -b + vite build
npm run test:e2e            # Playwright: chromium, msedge (if installed), mobile-chrome
npm run sync:fixtures       # refresh mocks from origin/feat/data-ai and origin/feat/intel
scripts/shots.sh shots "" forecast   # Playwright CLI screenshots at 360/768/1440 (dev server running)
```
Mock switches for testing states (localStorage): `vn.mock.fail`, `vn.mock.empty` (comma-separated path prefixes), `vn.mock.slow` (ms), `vn.mock.speed` (recorded-stream playback). See `src/mocks/flags.ts`.
Modes: copy `.env.example` to `.env.local`, then set `VITE_API_MODE=mock|hybrid|live`, `VITE_DATA_API` and `VITE_INTEL_API`.

## Phase status

| Phase | Exit check | Status |
|---|---|---|
| C-P0 · toolkit + scaffold | `npm run dev` shows the shell and all six routes in mock mode; build and smoke test green | **Met** (2026-11-28) |
| C-P1 · core screens | City Map, Command Center and Forecast in mock mode with every state; screenshots at 360/768/1440 | **Met** (2026-11-29). City Map with all layers and the drawer, the recorded stream end to end in the Command Center, and the Diwali episode in Forecast, all in mock mode with every state. 54 Playwright tests green on chromium, msedge and mobile-chrome (18 tests × 3 projects) |
| C-P2 · decisions and trust | C5–C9 | In progress: C5–C8 done; C9 (hybrid against laptop 1) next |
| C-P3 · completion | Playwright suite + Impeccable pass | Not started |

## Tasks

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| C0.1 | UI toolkit + design notes | R | Working | Taste, Impeccable, MotionSites and reanimate are installed as Claude Code skills in `~/.claude/skills`. `@playwright/cli` and `@playwright/test` are dev dependencies. Linear and Notion notes read. `docs/progress/C-design-notes.md` written |
| C0.2 | Standalone Vite app, fonts, ink tokens | R | Working | Vite 8, React 19, TS strict, Tailwind 4, Motion, TanStack Query, react-router 7, i18next (en), Leaflet + heat + markercluster + velocity, Recharts, jsPDF, SheetJS. Fonts from §12.4; `src/design/tokens.css` uses §12.5 ink values |
| C0.3 | Contract, API client, endpoints, SSE hook, NAQI helper | R | Working | `src/contract/types.ts` is §7.1 + §7.3 verbatim. `src/lib/api/{client,endpoints,hooks}.ts` handle mock/hybrid/live with two bases and query keys. `src/lib/live/useEventStream.ts`. `src/lib/naqi.ts` uses §11 band edges |
| C0.4 | Mocks | R | Working | Built from A's and B's fixtures via `scripts/sync-fixtures.mjs`: 30 simplified wards, stations, readings and series, grid, hotspots, fires, wind field, features, forecast (p10/p50/p90 + CAMS + persistence), episodes, the Diwali incident, the recorded investigation as JSON lines replayed with realistic timing, actions, two portfolios, verification, metrics, sources, alerts, citizen reports and brief. **13 stations, not 8**: A's fixture set is used as-is for hybrid parity |
| C0.5 | Shared components | R | Working | NaqiChip, OriginBadge, ProvenanceChip, StateViews (loading/empty/error+retry/stale + `QueryView`), KpiTile, RangeBar, PageTransition |
| C0.6 | Layout | R | Working | Left nav (6 items, icon + word, mobile sheet), top bar (search, replay indicator, live dot, notifications), Ctrl/⌘K palette (pages, wards, incidents), mock-data badge, demo sign-in |
| C0.7 | Playwright config + smoke test | R | Working | Projects `chromium`, `msedge`, `mobile-chrome` (360 px). Microsoft Edge 158 installed on laptop 2 (2026-11-29); smoke tests green on all three |
| C1 | City Map | R | Working | All 11 layers from mocks: ward NAQI choropleth, PM2.5 heatmap (leaflet.heat, AQI-band gradient), hotspots (severity outline, exposure priority), industry, construction, schools and hospitals (clustered), fires, stations (NAQI fill, health glyph, dashed ring = simulated), open incidents, wind particles (leaflet-velocity; paused under reduced motion). Layer panel doubles as the symbol legend; each row shows loading / count / None / Failed · Retry. KPI strip with origin badge and age. Right drawer for ward, station (24 h PM2.5 sparkline), hotspot (factor table, sensitive sites), fire, incident and OSM feature, with provenance chips and "Open incident". States: map skeleton, per-layer error + retry, whole-map error + retry, empty layers, stale banner (> 90 min or snapshot). Tests: `e2e/city-map.spec.ts` |
| C2 | Live updates | R | Working | Data + intel streams. `incident_opened` → toast with Open, notification, incident list refetch, and a single-run pulse at the incident (no loop). The replay indicator follows `replay_tick`. The mock spike opens the Diwali incident without a refresh (tested) |
| C3 | Agent Command Center | R | Working | Agent graph (10 agents in the 8 §6.1 stages; supervisor → data → sensor check → weather / attribution / forecast in parallel → mitigation → verifier → your approval → reporter, plus the verifier loop-back). States idle / running / waiting / done / failed come only from `reduceSteps(received steps)` in `src/lib/agentGraph.ts`; an edge draws in once when its event arrives. Live feed with tool calls, latency, ok/failed, Input/Output JSON toggles, evidence chips, agent filter, auto-follow. Hypotheses appear only after `hypothesis_ranked`: leading card (RangeBar range, strength, AI-written summary labelled, evidence for ✓ / against ✗ / missing) and alternatives. Evidence with coordinates focuses a mini-map. "Approve findings" opens Mitigation Studio when awaiting approval. States: skeleton, error + retry, no-investigation empty state with Start, dismissed reason, stream-offline stale banner. Tests: `e2e/command-center.spec.ts` checks at every sample that no node or edge changed at a seq beyond the steps received, and runs the recorded stream to awaiting_approval |
| C4 | Forecast & Early Warning | R | Working | Ward/station picker and PM2.5 / PM10 / NAQI switch (deep-linkable). Recharts chart: p10–p90 band, p50, CAMS (dashed), persistence (dotted), observed points, the NAQI 200 line in each unit, and a marker at the first crossing in either direction (the Diwali spike starts above and falls below at 02:00 IST). Thermal strip from the forecast's own bands. Drivers on request. Episode card (probability with its interval, start, peak, duration, graded stage, affected wards, provenance). Wards at risk list. Model MAE vs CAMS and persistence per horizon. "Issue advisory" → POST /api/alerts with the authority role header, showing the hi/te translations; errors stay in the dialog with Retry. States: chart skeleton, error + retry, empty forecast, no episode, stale banner (issued > 6 h ago). Tests: `e2e/forecast.spec.ts` |
| C5 | Mitigation Studio | R | Working | Incident header; budget (slider + number), max lead time and objective on top; "Run optimiser" → portfolio card (actions with per-action ranges, cost vs budget, slowest action, NAQI after, LP vs greedy comparison when B provides it); "Compare" runs a second budget or objective side by side (reduction, NAQI after / protected exposure, cost, lead time, uncertainty). Per-source sliders (fractions 0–1, with each source's contribution RangeBar) → POST /mitigation/simulate (debounced) → scenario chart (baseline band vs scenario band; the curve drops in over 240 ms). Every action's effect range and cost is an editable assumption, marked when edited, resettable, with its basis note; selected actions can set the sliders. Three separately labelled outputs: 1 estimated immediate impact, 2 forecast under assumptions, 3 observed after action (from /verification; "Not yet" until it exists). Changing the budget changes the portfolio (tested). States: skeleton, error + retry, no-ranked-sources empty state, optimiser error inline, incident picker when no id. Tests: `e2e/mitigation.spec.ts` |
| C6 | Approval flow | R | Working | Choose a portfolio → note → "Approve and assign" → POST /incidents/{id}/approve → Command Center. The (mock) graph resumes: the reporter runs, and on `report_ready` the Action plan panel shows the markdown (safe renderer, no HTML injection), the citations and the three alerts (en/hi/te). Approval is only offered while the incident is awaiting approval. Tested end to end |
| C7 | Incident Command | R | Working | Board by status (Detected, Awaiting approval, Acting, Closed, Dismissed) with progress rails. Drawer: timeline of agent steps and human actions; assignments with deadlines and overdue marking; linked citizen reports with photo (or "No photo"), text in its language, status, duplicate-of and the vision label with confidence; verification card (DiD effect, 95 % CI, method, treated vs comparison ward, warnings, observed vs counterfactual band chart, provenance; titled "Verified improvement" only when the whole CI is below zero); close / reopen. Today's brief panel. PDF per incident (jsPDF) and Excel of the board (SheetJS), both lazy-loaded. Closing shows the verification card (tested in the full demo loop). Uses three additive B endpoints (assignments, reports by incident, reopen), mocked and requested in contract notes. Tests: `e2e/incidents.spec.ts` |
| C8 | Trust & Model Centre | R | Working | In-page nav: Data sources (provider, last success, freshness min, simulated flag, licence, status; banner when a source is failing) · Models (version, evaluated-on split, computed date, metric count; placeholder models called out) · Evaluation (MAE vs CAMS and persistence per horizon as grouped bars, the model in the accent; "beats CAMS at n of m horizons"; p10–p90 coverage per horizon; RMSE, bias, anomaly and episode precision/recall, attribution top-1/top-3, agent tool-selection and citation accuracy, unnecessary calls, latency; "Not reported yet" where a metric is absent) · Limitations in plain words. All numbers from /api/trust/metrics, /api/trust/sources and /api/intel/metrics. Fixture or stub numbers are labelled placeholders, never presented as results. Blueprint grid. Tests: `e2e/trust.spec.ts` |
| C9 | Hybrid mode against laptop 1 | R | Not built | |
| C10 | Scenario layer on map | S | Working | "Plume and scenario" layer: a downwind cone from the newest open incident, built from the wind at that point (long and narrow in steady wind, short and wide in calm air), filled with the PM2.5 band at the source. "Baseline / With actions" switch: with actions draws the latest portfolio's smaller, lower-band cone over the dashed baseline. Labelled as a display estimate, not a dispersion model. Tested |
| C11 | Exposure overlays, hotspot movement, replay controls | S | Working | Population overlay (neutral steps, never AQI colours); 500 m buffers around every school and hospital (canvas renderer). Hotspot snapshots per replay hour with a slider and a dotted path. Replay controls on the top-bar indicator (episode, start/restart, +1 h, play/pause every 4 s, stop) on every screen. Fixes found here: Leaflet panes were covering popovers (map now isolated), and the phone layer panel was clipped by the map edge (now scrolls inside it). Tested |
| C12 | hi/te labels | S | Not built | |

## Completion checklist (spec)

- [ ] Six screens complete with loading, empty, error+retry, stale and success states
- [ ] Demo path from master §13 (authority part) works in mock mode and in hybrid mode against laptop 1
- [ ] Agent steps animate only on SSE events
- [ ] Contribution shown only as ranges; every number has unit, age and origin badge
- [ ] Nothing in master §12.9 avoid list present (Impeccable pass done)
- [ ] Playwright green on chromium, msedge, mobile-chrome
- [ ] `docs/progress/C.md` final

## Design process notes

- The Taste skill is loaded for design judgement. Its finish gate (`gate.mjs`) is built for marketing pages (hero, one section per screen) and does not fit app screens, so it is not run here. Its applicable rules are applied: one system, visible hover and press feedback, equal edges, 44 px tap targets, contrast, focus rings, no tilt and no looping decoration. Master §12 wins where they differ.
- Leaflet on touch devices answers real taps; e2e tests use `tap()` on mobile (`e2e/helpers.ts`).
