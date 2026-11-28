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
```
Modes: copy `.env.example` to `.env.local`, then set `VITE_API_MODE=mock|hybrid|live`, `VITE_DATA_API` and `VITE_INTEL_API`.

## Phase status

| Phase | Exit check | Status |
|---|---|---|
| C-P0 · toolkit + scaffold | `npm run dev` shows the shell and all six routes in mock mode; build and smoke test green | **Met** (2026-11-28). Smoke tests are green on chromium and mobile-chrome; msedge has not run because Edge is not installed on laptop 2 (see C0.7) |
| C-P1 · core screens | City Map, Command Center and Forecast in mock mode with every state; screenshots at 360/768/1440 | Not started |
| C-P2 · decisions and trust | C5–C9 | Not started |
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
| C0.7 | Playwright config + smoke test | R | Working | Projects `chromium`, `msedge`, `mobile-chrome` (360 px). 3 smoke tests pass on chromium and mobile-chrome. **msedge has not run:** Edge is not installed and Playwright's installer needs `sudo`. Run `sudo npx playwright install msedge` once on laptop 2; until then the config prints a warning and skips that project |
| C1 | City Map | R | Partial | Full-screen map, ward NAQI choropleth, stations, KPI strip, legend, ward focus from search. Remaining: layer toggles (heatmap, hotspots, fires, industry, construction, schools, hospitals, wind particles), drawer with provenance, "Open incident" |
| C2 | Live updates | R | Partial | Data and intel streams subscribed. `incident_opened` raises a toast and a notification. The replay indicator follows `replay_tick`. The mock stream opens the Diwali incident without a refresh. Remaining: one-time hotspot pulse |
| C3 | Agent Command Center | R | Partial | Live step feed from the recorded stream; steps appear only on their event. Remaining: agent graph, collapsible JSON, hypotheses, evidence mini-map |
| C4 | Forecast & Early Warning | R | Partial | Ward picker, peak with p10–p90 range, provenance, episode list. Remaining: chart, threshold marker, episode card, "Issue advisory" |
| C5 | Mitigation Studio | R | Partial | Action catalogue with assumption labels and effect ranges. Remaining: sliders, simulate, optimiser, compare, three labelled outputs |
| C6 | Approval flow | R | Not built | Mock approve, assign and reporter replay already exist in `src/mocks` |
| C7 | Incident Command | R | Partial | Incidents grouped by status with a progress rail. Remaining: board, drawer, timeline, assignments, citizen reports, verification card, close/reopen, brief, PDF/Excel export |
| C8 | Trust & Model Centre | R | Partial | Data sources and metric tables from `/api/trust/*` and `/api/intel/metrics`; blueprint grid. Remaining: evaluation comparison charts, limitations |
| C9 | Hybrid mode against laptop 1 | R | Not built | |
| C10 | Scenario layer on map | S | Not built | |
| C11 | Exposure overlays, hotspot slider, replay controls | S | Not built | |
| C12 | hi/te labels | S | Not built | |

## Completion checklist (spec)

- [ ] Six screens complete with loading, empty, error+retry, stale and success states
- [ ] Demo path from master §13 (authority part) works in mock mode and in hybrid mode against laptop 1
- [ ] Agent steps animate only on SSE events
- [ ] Contribution shown only as ranges; every number has unit, age and origin badge
- [ ] Nothing in master §12.9 avoid list present (Impeccable pass done)
- [ ] Playwright green on chromium, msedge, mobile-chrome
- [ ] `docs/progress/C.md` final
