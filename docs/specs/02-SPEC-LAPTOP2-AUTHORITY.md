# Laptop 2 — Part C (Authority Platform)

Branch `feat/authority` · Folder `apps/authority/` only · Dev server `:5174` · Progress `docs/progress/C.md`.
C builds the screens judges watch for most of the demo. Theme: **ink**. Read master spec §4 (isolation), §7 (contract), §8 (API), §12 (UI system) and §13 (demo) before starting.

Starter folders to read and adapt (restyle to master §12, rename to VayuNetra, never commit `starter/`): `starter/01-frontend-foundation` (app shell, providers, API client with mock/hybrid/live, query hooks, error boundary, motion presets, shadcn primitives, Playwright config) and `starter/02-dashboard-kit` (sidebar layout, command palette, chart cards, KPI tiles, sparklines, data table, export menu, alert cards, Leaflet map with heat/cluster layers, root-cause graph, audit timeline).

C is a **standalone Vite app**: its own `package.json`, its own copy of the contract (`src/contract/types.ts` = master §7.3 verbatim), its own mocks, its own design tokens (master §12.4–12.6, ink values), its own API client using `VITE_API_MODE`, `VITE_DATA_API` (default `http://localhost:8000/api`), `VITE_INTEL_API` (default `http://localhost:8001/api`). `vite.config.ts` uses `base: '/authority/'`. Nothing outside `apps/authority/` is touched. Tasks marked **R** are required for completion; **S** are stretch.

Routes: `/authority/` City Map · `/authority/incident/:id` Agent Command Center · `/authority/forecast` · `/authority/mitigation/:incidentId?` · `/authority/incidents` · `/authority/trust`. Demo sign-in screen with an "Enter as authority" button (no real auth).

## C-P0 · Toolkit and own scaffold (H0–H2)

| # | Task | R/S |
|---|---|---|
| C0.1 | Install the UI toolkit from master §12.1 (Taste, Impeccable, MotionSites, reanimate, Playwright CLI); read the Linear and Notion notes in awesome-design-md; write `docs/progress/C-design-notes.md` (one page: how the six screens apply them) | R |
| C0.2 | `apps/authority`: Vite + React 19 + TypeScript strict + Tailwind 4 + Motion + TanStack Query + react-router + i18next (en first; hi/te later) + Leaflet + leaflet.heat + leaflet.markercluster + leaflet-velocity + Recharts + jsPDF + SheetJS; fonts from master §12.4; tokens.css (ink) | R |
| C0.3 | `src/contract/types.ts` verbatim; `src/lib/api` client + `endpoints.ts` for every route in master §8 used by C, with query keys; `src/lib/live/useEventStream`; `src/lib/naqi` band helper (master §11 edges) | R |
| C0.4 | `src/mocks/`: Hyderabad wards (simplified GeoJSON), 8 stations, readings, hotspots, fires, a Diwali incident, a **recorded investigation stream** as JSON lines replayed with realistic timing, forecast with p10/p50/p90 + CAMS + persistence, episode, actions, two portfolios, verification, metrics | R |
| C0.5 | Shared components: NaqiChip, OriginBadge (master §12.5 glyphs), ProvenanceChip (origin + provider + age), StateViews (skeleton/empty/error+retry/stale), KpiTile, RangeBar (for contributions), PageTransition | R |
| C0.6 | Layout: left nav (6 items, icon + word), top bar (ward search, replay indicator, live dot, notifications), Ctrl/⌘K command palette | R |
| C0.7 | Playwright config (`chromium`, `msedge`, `mobile-chrome`) + one smoke test | R |

Exit: `npm run dev` in `apps/authority` shows the shell with all six routes in mock mode; build + smoke test green.

## C-P1 · Core screens (H2–H11)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| C1 | **City Map**: full-screen Leaflet; layer toggles — stations (health icons), ward NAQI choropleth, interpolated heatmap, hotspots with exposure priority, fires, industry, construction, schools, hospitals, wind particles; KPI strip (city NAQI, worst ward, active incidents, data freshness); right drawer for any clicked item with provenance chips and "Open incident" | 1–15, 46–60, 241–242, 256–267 | R | Every layer renders from mocks; drawer shows provenance |
| C2 | Live updates: subscribe to data and intel streams; new incident → toast + one-time hotspot pulse; replay indicator follows `replay_tick` | 60, 184 | R | Mock stream makes the incident appear without refresh |
| C3 | **Agent Command Center**: left = agent graph (8 nodes from master §6.1, states idle/running/done/failed; edges light up only when SSE events arrive); right = live feed of tool calls and findings (collapsible JSON, latency); bottom = hypotheses — leading hypothesis card (RangeBar contribution, strength, evidence for ✓, evidence against ✗, missing evidence), alternatives list; evidence items with coordinates focus a mini-map | 16–45, 310, 316–318 | R | Recorded stream plays end to end; nothing animates before its event |
| C4 | **Forecast & Early Warning**: station/ward picker; chart with p10–p90 band, p50 line, CAMS and persistence dashed, observed line; NAQI 200 threshold with crossing marker; episode card (probability, start, peak, duration, graded stage, affected wards); "Issue advisory" → `POST /api/alerts` | 61–75, 329, 338 | R | Diwali episode shown |

Exit: City Map, Command Center and Forecast work in mock mode with every state (loading/empty/error/stale/success); screenshots at 360/768/1440 reviewed against master §12.9.

## C-P2 · Decisions and trust (H11–H19)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| C5 | **Mitigation Studio**: incident header; action table with editable effect range and cost (marked "assumption"); per-source sliders → simulate → scenario chart (baseline vs scenario bands); budget + max lead time → "Run optimiser" → portfolio card with greedy comparison; "Compare" runs a second budget/objective side by side (reduction, protected exposure, cost, lead time, uncertainty); three outputs labelled separately: estimated immediate, forecast under assumptions, observed (after action) | 211–240, 330–331 | R | Changing budget changes the portfolio |
| C6 | Approval flow: choose portfolio → approve → assignments → Command Center shows reporter step and the report (markdown + citations + three alerts) | 245, 316 | R | Approve resumes the (mock) graph |
| C7 | **Incident Command**: board by status with progress rail; drawer — timeline (agent steps + human actions), assignments with deadlines, linked citizen reports with photos and vision label, verification card (DiD effect + CI + warnings + before/after chart), close/reopen; daily brief panel; PDF (jsPDF) and Excel (SheetJS) export | 244–255, 286–300, 342 | R | Closing shows the verified-improvement card; exports open |
| C8 | **Trust & Model Centre**: Data sources (provider, freshness, simulated flag, licence); Models (version, train/test dates); Evaluation — forecast MAE/RMSE/bias/coverage vs CAMS and persistence per horizon (bar comparison), anomaly and episode precision/recall, attribution top-1/top-3, agent tool-selection and citation accuracy; Limitations in plain words; blueprint-grid background | 295–297, 332 | R | All numbers from `/api/trust/metrics` + `/api/intel/metrics` (mocks until hybrid) |
| C9 | Switch to `VITE_API_MODE=hybrid` against laptop 1's dev servers (same Wi-Fi: use laptop 1's LAN IP in `.env.local`); fix contract mismatches and log them in `docs/contract-notes/C.md` | — | R | Demo path runs on real A/B data where available |
| C10 | Scenario layer on map (baseline vs intervention, plume cone along wind) | 260, 270 | S | Toggle works |
| C11 | Exposure overlays (population, school/hospital buffers), hotspot movement slider, replay controls | 59, 259, 264 | S | Controls work |
| C12 | hi/te labels for key authority strings | — | S | Language switch works |

## C-P3 · Completion (H19–H21)

Playwright tests in `apps/authority/e2e` (map loads, incident opens, Command Center completes the recorded stream, optimiser returns, approve, Incident Command closes with verification, Trust Centre numbers present) on chromium, msedge and mobile-chrome · Impeccable pass over all six screens · every empty/error/stale state checked · progress final.

### Part C completion checklist
- [ ] Six screens complete with loading, empty, error+retry, stale and success states
- [ ] Demo path from master §13 (authority part) works in mock mode and in hybrid mode against laptop 1
- [ ] Agent steps animate only on SSE events
- [ ] Contribution shown only as ranges; every number has unit, age and origin badge
- [ ] Nothing in master §12.9 avoid list present (Impeccable pass done)
- [ ] Playwright green on chromium, msedge, mobile-chrome
- [ ] `docs/progress/C.md` final
→ Open PR `feat/authority → main` titled "Part C complete".
