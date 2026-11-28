# VayuNetra — Master Spec (the whole application)

VayuNetra — "the eye on the air" (Sanskrit *vāyu*, air · *netra*, eye).
AI NEXTGEN Hackathon 2026 · Problem: AI-powered smart air pollution monitoring, root-cause identification and mitigation.
Deliverables: PPT, 5-minute video, source code on GitHub. **Deadline: Monday 30 Nov 2026, before 06:00 IST.**

Every Claude Code session reads this file first, then its laptop spec, then its progress file. This file is the single source of truth for the product, the shared contract, the UI system, ownership and the git workflow.

---

## 1. Product

VayuNetra is an environmental investigation and decision-support platform for one city (demo city: **Hyderabad**). It answers five questions for every ward: what is the air like, where are the hotspots, why is it happening, what happens next, and what should we do. One loop runs end to end: **Monitor → Investigate → Predict → Mitigate → Verify**.

A detected pollution event automatically opens an incident and starts a multi-agent investigation. Agents call deterministic engines for every number, rank probable sources with evidence for and against, forecast the episode, optimise a budget-constrained action portfolio, wait for human approval, notify citizens in English, Hindi and Telugu, and later measure whether the action worked.

## 2. Non-negotiable principles

1. **Engines compute, agents explain.** No LLM ever produces a number, forecast or percentage shown to users.
2. **Provenance on every value** (§7.1). Simulated and replay data are flagged at ingestion and labelled in the UI.
3. **Uncertainty everywhere** (§7.2).
4. **Honest wording.** "Leading hypothesis", "probable source", "evidence-weighted contribution" shown as a range. Never "caused by", never "source apportionment", never a named facility.
5. **Event-driven.** An anomaly opens an incident and starts an investigation without anyone clicking.
6. **Human approval** before anything reaches authorities or citizens.
7. **Free only.** No paid API, hosting or expiring trial.
8. **Demo-proof.** Replay mode and cached snapshots mean the demo never depends on live APIs or live LLMs.
9. **Chrome and Edge, mobile responsive.**

## 3. Team, laptops, parts, branches

| Laptop | Claude account | Part | Branch | GitHub account | Spec | Prompts |
|---|---|---|---|---|---|---|
| 1 | Account 1 | **A · Data & ML** | `feat/data` | GitHub #1 | `01-SPEC-LAPTOP1-DATA-AI.md` | `PROMPTS-LAPTOP1.md` (terminal A) |
| 1 | Account 1 | **B · AI Intelligence** | `feat/intel` | GitHub #2 | `01-SPEC-LAPTOP1-DATA-AI.md` | `PROMPTS-LAPTOP1.md` (terminal B) |
| 2 | Account 2 | **C · Authority Platform** | `feat/authority` | GitHub #3 | `02-SPEC-LAPTOP2-AUTHORITY.md` | `PROMPTS-LAPTOP2.md` |
| 3 | Account 2 | **D · Citizen + Integration** | `feat/citizen` | GitHub #4 | `03-SPEC-LAPTOP3-CITIZEN.md` | `PROMPTS-LAPTOP3.md` |

Laptop 1 uses **two separate clones** (`~/vayunetra-a`, `~/vayunetra-b`), each with its own git identity and push credentials, and two Claude Code terminals.

## 4. Isolated development — how four parts never wait for each other

Each part is a **separate unit** with its own folder, dependencies, dev server, mocks and tests. Nothing is shared until merge except this spec and the contract in §7–§9, which every part implements independently.

| Unit | Folder | Runs as | Dev port | Talks to |
|---|---|---|---|---|
| A · Data API | `services/api/` | FastAPI app `vayunetra_api` | 8000 | Supabase (tables 0xxx) |
| B · Intelligence | `services/intel/` | Python package `vayunetra_intel` exposing `router: APIRouter` + `dev_app.py` | 8001 | Supabase (tables 1xxx); A through **ports** (§4.1) |
| C · Authority app | `apps/authority/` | Standalone Vite app, `base: '/authority/'` | 5174 | A and B APIs, or its own mocks |
| D · Citizen app | `apps/web/` | Vite app, `base: '/'` (landing + citizen) | 5173 | A and B APIs, or its own mocks |

### 4.1 Ports and adapters (B ↔ A)

B never imports A's code before merge. `services/intel/vayunetra_intel/ports.py` defines the functions B needs from A (signatures in §9.2). It has three adapters, chosen by `PORTS_MODE`:
- `stub` — reads B's own fixtures (default; works from minute one).
- `http` — calls A's dev API on `http://localhost:8000/api` (both run on laptop 1, so B can use real data as soon as A's endpoints exist).
- `inproc` — imports A's engines directly (set at integration).

Events: A's `/api/events` SSE emits `pollution_event`. In `http` mode B subscribes to it; in `stub` mode B's `POST /api/intel/dev/inject-event` injects one; in `inproc` mode A's event bus calls B's handler directly.

### 4.2 Frontends

C and D are two separate Vite apps, each with its own copy of the contract types (`src/contract/types.ts` = §7.3 verbatim), its own mocks, its own design tokens (§12, identical values) and its own API client with `VITE_API_MODE=mock|hybrid|live`, `VITE_DATA_API`, `VITE_INTEL_API`. After merge they are served from one domain: `/` → citizen app, `/authority/` → authority app, `/api/*` → backend. Deduplicating shared code into `packages/` is optional polish after integration, never a blocker.

### 4.3 Database

One Supabase free project for the team. A owns migrations `supabase/migrations/0001_*.sql…0099_*`; B owns `1001_*…1099_*`. B's tables reference A's rows by text id only (no foreign keys across parts), so each migration set applies on its own.

## 5. Folder ownership

```
vayunetra/
├── docs/specs, docs/prompts            setup person on main (read-only afterwards)
├── docs/progress/A.md B.md C.md D.md   each part its own file
├── docs/contract-notes/A.md …          each part its own file
├── services/api/**                     A
├── ml/**                               A
├── data/{geo,replay,history,snapshots,fixtures}/**   A
├── supabase/migrations/00xx_*.sql      A
├── services/intel/**                   B
├── data/{synthetic_events,regulations,actions,agent_eval}/**   B
├── supabase/migrations/10xx_*.sql      B
├── apps/authority/**                   C (incl. apps/authority/e2e)
├── apps/web/**                         D
├── e2e/** (cross-app), scripts/**      D
├── package.json, vercel.json, README.md, CLAUDE.md, requirements.txt (root)   D
└── .gitignore                          setup person on main (starter/, .env, node_modules, __pycache__, dist)
```

Rules: write only inside your folders. Never pull or merge another part's branch before your part is complete; read others with `git show origin/<branch>:<path>`. Contract changes are additive only and logged in `docs/contract-notes/<part>.md`. snake_case in every API payload and contract type.

## 6. Architecture

```
Sources ─► A ingest ─► Supabase Postgres/PostGIS ─► A engines (NAQI, forecast, episodes, anomalies, hotspots, trend)
                                                           │ pollution_event
                                                           ▼
                                    B LangGraph investigation ─► B engines (evidence, attribution, mitigation, optimiser, verification)
                                                           │
                         FastAPI /api ◄────────────────────┘  (A app mounts B router at integration)
                              │  REST + SSE
                ┌─────────────┴─────────────┐
           C authority app            D citizen app + landing
```

Eight engines: data collection, pollution analysis, root-cause AI, prediction, hotspots, mitigation, citizen platform, authority platform.

### 6.1 Agent graph (B builds, C shows)

1. `supervisor` — plans and routes.
2. `data_agent` — readings, weather, fires for the incident's place and time.
3. `sensor_validation` — real event vs sensor fault; fault → incident `dismissed` with reason, run ends.
4. In parallel: `weather_transport` (calm, inversion, back-trajectory) · `source_attribution` (evidence fusion + XGBoost; calls traffic, industrial, construction, fire and citizen-report tools) · `forecast_agent` (forecast + episode risk).
5. `mitigation_agent` — scenarios + budget optimiser.
6. `verifier` — every claim must cite evidence ids and every number must appear in evidence; insufficient → back to step 4 (max 2 loops).
7. `human_approval` — LangGraph `interrupt`; resumes on approve.
8. `reporter` — action plan with regulation citations; alerts in en/hi/te.

### 6.2 LLM gateway (B)

Task registry → primary + fallback provider: **Gemini free tier** (reasoning, vision) and **Groq free tier** (open-weight Llama/Qwen, fast). 12 s timeout, one jittered retry, then fallback; Pydantic validation with one repair attempt; 24 h response cache; call log (task, provider, latency, ok, fallback_used — never prompts or keys). `DEMO_MODE=true` replays cached responses; every task also has a deterministic text fallback.

## 7. Shared contract

### 7.1 Provenance (on every value-bearing object)

```ts
type Origin = 'observed' | 'modelled' | 'forecast' | 'interpolated' | 'simulated' | 'replay';
interface Uncertainty { kind: 'interval' | 'range' | 'strength' | 'quality'; low?: number; high?: number; level?: 'low' | 'medium' | 'high'; note?: string }
interface Provenance {
  origin: Origin;
  provider: string;          // 'openaq' | 'open-meteo-cams' | 'open-meteo-weather' | 'nasa-firms' | 'osm' | 'vayunetra-forecast@v1' | 'sensor-sim' | 'replay:diwali_2025' ...
  is_simulated: boolean;
  observed_at?: string;      // ISO UTC
  generated_at: string;      // ISO UTC
  resolution: string;        // 'station' | 'grid-11km' | 'grid-1km' | 'ward' | 'city'
  averaging_period?: string; // '1h' | '8h' | '24h'
  quality_score?: number;    // 0..1
  uncertainty?: Uncertainty;
  lineage?: string[];
  stale?: boolean;           // served from snapshot
}
```

### 7.2 Uncertainty by engine

| Engine | Kind |
|---|---|
| Monitoring | `quality` (sensor checks + completeness) |
| Hotspots | `interval` from interpolation error |
| Attribution | `range` for contribution + `strength` low/medium/high |
| Forecast | `interval` p10–p90 |
| Mitigation | `range` of outcome |
| Verification | `interval` (CI of the effect) |

### 7.3 Types (`types.ts` in C and D, Pydantic models in A and B — identical fields)

```ts
type Pollutant = 'pm25' | 'pm10' | 'no2' | 'so2' | 'co' | 'o3' | 'nh3';
type NaqiBand = 'good' | 'satisfactory' | 'moderate' | 'poor' | 'very_poor' | 'severe';
type SourceCategory = 'traffic' | 'construction_dust' | 'industry' | 'waste_burning' | 'biomass_burning' | 'road_dust' | 'natural_dust' | 'regional_transport' | 'household' | 'other';
type IncidentStatus = 'detected' | 'investigating' | 'awaiting_approval' | 'action_assigned' | 'verifying' | 'closed' | 'dismissed';
type Lang = 'en' | 'hi' | 'te';

interface Ward { id: string; name: string; centroid: [number, number]; population?: number }
interface Station { id: string; name: string; lat: number; lng: number; ward_id: string; kind: 'reference' | 'lowcost' | 'grid' | 'simulated'; provider: string; is_simulated: boolean; health: 'ok' | 'stale' | 'flatline' | 'drift' | 'offline'; naqi?: Naqi }
interface Reading { station_id: string; pollutant: Pollutant; value: number; unit: 'ug/m3' | 'mg/m3' | 'ppb'; provenance: Provenance }
interface Naqi { value: number; band: NaqiBand; dominant: Pollutant; sufficient: boolean; sub_indices: Partial<Record<Pollutant, number>>; provenance: Provenance }
interface Weather { temp_c: number; rh: number; wind_speed_ms: number; wind_dir_deg: number; pressure_hpa?: number; blh_m?: number; precip_mm?: number; provenance: Provenance }
interface AirNow { place: { ward_id: string; name: string; lat: number; lng: number }; naqi: Naqi; readings: Reading[]; weather: Weather; cigarettes_equiv?: number }
interface Fire { id: string; lat: number; lng: number; detected_at: string; frp?: number; confidence: string; provenance: Provenance }
interface Hotspot { id: string; centroid: [number, number]; polygon: GeoJSON.Polygon; ward_ids: string[]; peak_pm25: number; duration_h: number; severity: 'warning' | 'severe' | 'critical'; exposure_priority: number; factors: { name: string; value: number; weight: number }[]; sensitive_sites: { kind: 'school' | 'hospital'; name: string }[]; provenance: Provenance }
interface ForecastPoint { valid_at: string; horizon_h: number; p10: number; p50: number; p90: number; cams?: number; persistence?: number; observed?: number }
interface Forecast { target: { kind: 'station' | 'ward'; id: string }; pollutant: Pollutant | 'naqi'; issued_at: string; model_version: string; points: ForecastPoint[]; drivers?: { feature: string; impact: number }[]; provenance: Provenance }
interface Episode { ward_id: string; threshold: number; probability: number; start_at?: string; peak_at?: string; peak_value?: number; duration_h?: number; graded_stage?: 'I' | 'II' | 'III' | 'IV'; provenance: Provenance }
interface PollutionEvent { id: string; ward_id: string; lat: number; lng: number; pollutant: Pollutant; value: number; baseline: number; z: number; detected_at: string; station_ids: string[]; severity: 'warning' | 'severe' | 'critical'; is_replay: boolean }
interface Evidence { id: string; kind: 'pollutant_ratio' | 'wind' | 'trajectory' | 'land_use' | 'fire' | 'traffic' | 'citizen_report' | 'neighbour_station' | 'timing' | 'regulation'; summary: string; value?: number; unit?: string; supports: SourceCategory[]; contradicts: SourceCategory[]; lat?: number; lng?: number; provenance: Provenance }
interface Hypothesis { source: SourceCategory; rank: number; contribution_low: number; contribution_high: number; strength: 'low' | 'medium' | 'high'; evidence_for: string[]; evidence_against: string[]; missing: string[]; explanation?: string }
interface Incident { id: string; kind: 'spike' | 'episode' | 'citizen' | 'fire'; ward_id: string; lat: number; lng: number; pollutant: Pollutant; peak_value: number; detected_at: string; status: IncidentStatus; severity: 'warning' | 'severe' | 'critical'; is_replay: boolean; investigation_id?: string; summary?: string }
interface AgentStep { seq: number; agent: string; kind: 'step_started' | 'tool_called' | 'tool_result' | 'finding' | 'hypothesis_ranked' | 'verifier_decision' | 'awaiting_approval' | 'report_ready' | 'run_failed' | 'run_finished'; tool?: string; input?: unknown; output?: unknown; ms?: number; ok?: boolean; at: string }
interface Action { id: string; name: string; targets: SourceCategory[]; effect_low: number; effect_high: number; cost_inr: number; lead_time_h: number; department: string; is_assumption: true; note: string }
interface ScenarioResult { baseline_pm25: number; immediate: { low: number; high: number }; forecast_impact: ForecastPoint[]; naqi_after: { low: number; high: number }; per_action: { action_id: string; low: number; high: number }[]; assumptions: string[] }
interface Portfolio { id: string; incident_id: string; budget_inr: number; objective: 'reduction' | 'protected_exposure'; actions: string[]; total_cost_inr: number; scenario: ScenarioResult; method: 'lp' | 'greedy'; greedy_comparison?: { actions: string[]; reduction_mid: number } }
interface Assignment { id: string; incident_id: string; action_id: string; department: string; deadline: string; status: 'pending' | 'in_progress' | 'done' }
interface Verification { incident_id: string; method: 'did' | 'before_after' | 'weather_normalised'; treated_ward: string; control_ward?: string; effect: number; ci_low: number; ci_high: number; before: ForecastPoint[]; after: ForecastPoint[]; warnings: string[]; provenance: Provenance }
interface Report { id: string; incident_id: string; markdown: string; citations: { title: string; url: string }[]; alerts: Record<Lang, string> }
interface Investigation { id: string; incident_id: string; status: 'running' | 'awaiting_approval' | 'finished' | 'failed'; steps: AgentStep[]; evidence: Evidence[]; hypotheses: Hypothesis[]; forecast?: Forecast; episode?: Episode; portfolios?: Portfolio[]; report?: Report }
interface CitizenReport { id: string; kind: 'burning' | 'dust' | 'smoke' | 'other'; lat: number; lng: number; photo_url?: string; text?: string; lang: Lang; created_at: string; status: 'received' | 'checked' | 'linked' | 'duplicate'; incident_id?: string; vision?: { label: string; confidence: number }; duplicate_of?: string }
interface Alert { id: string; audience: 'citizen' | 'authority'; ward_id: string; kind: 'naqi' | 'episode' | 'hotspot' | 'festival' | 'school' | 'incident'; severity: 'info' | 'warning' | 'severe'; message: Record<Lang, string>; created_at: string; incident_id?: string }
interface ModelMetric { model: string; version: string; metric: string; horizon_h?: number; value: number; baseline?: { name: string; value: number }; split: string; computed_at: string }
interface SourceStatus { provider: string; last_success?: string; freshness_min?: number; is_simulated: boolean; licence: string; ok: boolean }
interface ReplayState { active: boolean; episode_id?: string; clock?: string; step_h?: number }
interface ApiError { error: { code: string; message: string; detail?: unknown } }
```

## 8. API

All JSON, snake_case, prefix `/api`. Errors return `ApiError`. During development A serves on :8000, B on :8001; after integration one origin.

### 8.1 A — Data API (`services/api`)

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{ ok, mode, replay, versions }` |
| GET | `/api/meta/wards` | GeoJSON FeatureCollection (properties = `Ward`) |
| GET | `/api/meta/features?kind=roads_major\|industrial\|construction\|school\|hospital` | GeoJSON |
| GET | `/api/air/now?lat=&lng=` or `?ward_id=` | `AirNow` |
| GET | `/api/air/stations` | `Station[]` (with latest `naqi`) |
| GET | `/api/air/series?station_id=&pollutant=&hours=` | `Reading[]` |
| GET | `/api/air/grid?pollutant=` | GeoJSON points: `{ value, provenance }` |
| GET | `/api/air/wards` | `{ ward_id, naqi: Naqi }[]` |
| GET | `/api/weather/now?lat=&lng=` | `Weather` |
| GET | `/api/weather/wind-field` | leaflet-velocity JSON |
| GET | `/api/fires?since_h=` | `Fire[]` |
| GET | `/api/hotspots` | `Hotspot[]` |
| GET | `/api/forecast?kind=&id=&pollutant=&explain=` | `Forecast` |
| GET | `/api/episodes` | `Episode[]` |
| GET | `/api/events/recent?hours=` | `PollutionEvent[]` |
| GET | `/api/trust/metrics` | `ModelMetric[]` (A's models) |
| GET | `/api/trust/sources` | `SourceStatus[]` |
| POST | `/api/replay/start` `{ episode_id }` | `ReplayState` |
| POST | `/api/replay/step` `{ hours }` | `ReplayState` |
| POST | `/api/replay/stop` | `ReplayState` |
| GET | `/api/replay/state` | `ReplayState` |
| GET | `/api/stream` | **SSE**: `pollution_event` (PollutionEvent), `naqi_updated`, `replay_tick` |

### 8.2 B — Intelligence API (`services/intel`, router prefix `/api`)

| Method | Path | Returns |
|---|---|---|
| GET | `/api/incidents?status=` | `Incident[]` |
| GET | `/api/incidents/{id}` | `Incident & { investigation?: Investigation }` |
| POST | `/api/incidents/{id}/investigate` | `{ investigation_id }` |
| POST | `/api/incidents/{id}/approve` `{ portfolio_id, note }` | `Investigation` |
| POST | `/api/incidents/{id}/dismiss` `{ reason }` | `Incident` |
| POST | `/api/incidents/{id}/assign` `{ portfolio_id }` | `Assignment[]` |
| POST | `/api/incidents/{id}/close` | `Incident` |
| GET | `/api/investigations/{id}` | `Investigation` |
| GET | `/api/investigations/{id}/stream` | **SSE** `AgentStep` (heartbeat 15 s) |
| GET | `/api/mitigation/actions` | `Action[]` |
| POST | `/api/mitigation/simulate` `{ incident_id, reductions: Record<SourceCategory, number> }` | `ScenarioResult` |
| POST | `/api/mitigation/optimise` `{ incident_id, budget_inr, max_lead_time_h, objective }` | `Portfolio` |
| GET | `/api/verification/{incident_id}` | `Verification` |
| GET | `/api/alerts?ward_id=&audience=` | `Alert[]` |
| POST | `/api/alerts` `{ ward_id, kind, severity, message_en }` | `Alert` (translated, needs authority role) |
| POST | `/api/push/subscribe` | 204 |
| POST | `/api/reports` (multipart: photo, kind, lat, lng, text, lang, consent) | `CitizenReport` |
| GET | `/api/reports?ids=` | `CitizenReport[]` |
| POST | `/api/assistant/ask` `{ question, lang, ward_id? }` | **SSE** `{ delta }` … `{ done, citations, tools_used }` |
| GET | `/api/brief/today` | `Report` |
| GET | `/api/intel/metrics` | `ModelMetric[]` (B's models + agents) |
| GET | `/api/intel/stream` | **SSE**: `incident_opened`, `incident_updated`, `alert_created` |
| POST | `/api/intel/dev/inject-event` | dev only: injects a `PollutionEvent` |

### 8.3 Frontend modes

`VITE_API_MODE=mock` (own mocks only) · `hybrid` (calls `VITE_DATA_API` and `VITE_INTEL_API`; falls back to mocks on network error/404/501 and shows a small "mock data" badge) · `live` (no fallback). Default during development: mock, switching to hybrid as soon as the other parts' dev servers exist on the same network.

## 9. Database and A→B interface

### 9.1 Tables

A (0xxx): `wards`, `features`, `stations`, `readings`, `weather`, `fires`, `naqi_hourly`, `forecasts`, `episodes`, `hotspots`, `pollution_events`, `model_metrics`, `replay_state`, `snapshots`.
B (1xxx): `incidents`, `investigations`, `agent_steps`, `evidence`, `hypotheses`, `actions`, `portfolios`, `assignments`, `verifications`, `citizen_reports`, `alerts`, `push_subscriptions`, `doc_chunks (embedding vector(768))`, `ai_calls`, `ai_cache`, `intel_metrics`, LangGraph checkpoint tables.
Every measurement row carries provenance columns: `origin, provider, is_simulated, observed_at, generated_at, resolution, averaging_period, quality_score, unc_kind, unc_low, unc_high, unc_level, lineage jsonb`.

### 9.2 Port functions B needs from A (A implements, B stubs until integration)

```python
naqi_now(ward_id: str) -> Naqi
readings_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Reading]
series(station_id: str, pollutant: str, hours: int) -> list[Reading]
weather_at(lat: float, lng: float, at: datetime) -> Weather
wind_history(lat: float, lng: float, hours: int) -> list[Weather]
fires_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Fire]
features_near(lat: float, lng: float, radius_km: float, kinds: list[str]) -> GeoJSON
forecast(kind: str, id: str, pollutant: str) -> Forecast
episode(ward_id: str) -> Episode | None
hotspots() -> list[Hotspot]
ward_series(ward_id: str, pollutant: str, hours: int) -> list[Reading]     # for verification
weather_normalised(ward_id: str, pollutant: str, hours: int) -> list[ForecastPoint]
replay_clock() -> datetime                                                 # virtual "now"
```
A exposes each as an engine function in `vayunetra_api.engines.ports_impl` and as the HTTP endpoints in §8.1.

## 10. Data sources (free)

| Source | Use | Key |
|---|---|---|
| Open-Meteo Air Quality (CAMS) | grid pollutants, AOD, dust, 5-day CAMS forecast | none |
| Open-Meteo Weather + archive | weather, wind, boundary layer, history | none |
| OpenAQ v3 | Hyderabad ground stations | free key |
| NASA FIRMS | active fires | free map key |
| OpenStreetMap / Overpass | roads, industry, construction, schools, hospitals (pre-fetched to `data/geo`) | none |
| Kaggle "Air Quality Data in India (2015–2020)" | training history (Hyderabad stations) | download once |
| Simulated | low-cost sensors, traffic volume, factory stacks | always `is_simulated=true` |
| Replay episodes | `diwali_2025` (night spike), `bhogi_2026` (morning bonfires) | `origin='replay'` |

## 11. Indian NAQI

CPCB breakpoints; sub-index per pollutant; NAQI = max sub-index; needs ≥ 3 pollutants including PM2.5 or PM10 (`sufficient=false` otherwise). Averaging: PM, NO2, SO2, NH3 24 h; CO, O3 8 h max. Bands: Good 0–50, Satisfactory 51–100, Moderate 101–200, Poor 201–300, Very Poor 301–400, Severe 401–500. Never show US/EU AQI as "AQI". A implements the engine; C and D use a band helper with the same band edges.

## 12. UI system (C and D both follow this exactly)

VayuNetra looks like a calm, precise instrument: neutral surfaces, clear type, and the AQI colour as the only loud thing on the page. Each screen says plainly what it does, has one primary button and one bright moment.

### 12.1 Toolkit (install on laptops 2 and 3 before UI work)

| Tool | Use |
|---|---|
| Taste skill — github.com/Leonxlnx/taste-skill | Design judgement while building |
| Impeccable — github.com/pbakaus/impeccable | Polish pass at the end of each phase |
| awesome-design-md — github.com/VoltAgent/awesome-design-md | Read Linear, Notion, Stripe, Apple notes before designing |
| MotionSites skill — github.com/Motionsites-AI/claude-skill | Landing scroll story |
| reanimate — github.com/NiazMorshed2007/reanimate | Recreate reference animations |
| img2threejs — github.com/img2threejs/img2threejs | City model / point cloud |
| Playwright CLI — `@playwright/cli` | Screenshots at 360 / 768 / 1440 on Chrome and Edge |

Component sources: **shadcn/ui** (+ shadcn Studio) as the base; Magic UI, React Bits, Motion Primitives, Animate UI, Smooth UI, Fancy Components, Eldora UI, Kibo UI, Aceternity UI, Hero UI, 21st.dev for motion and data pieces; Flowbite, Preline, HyperUI, DaisyUI, Float UI, Meraki UI, Tail Grids, Jolly UI, Coss UI, ReUI, Watermelon UI, Lightswind, Skyper UI, Flyon UI, Glassy UI, Beautiful UI, 8bitcn for layout patterns. Copy components in and restyle to these tokens; never ship a library's default look.

### 12.2 References

| Area | Reference | Where |
|---|---|---|
| Animation | Apple | Landing scroll story, page transitions |
| Onboarding | Duolingo | Citizen first run, one question per step |
| UI design | Linear | Authority screens, Command Center |
| Typography | Pentagram | Headings, big numbers, report PDF |
| Minimalism | Muji | My Air |
| Search | Airbnb | Ward/place search, Ctrl/⌘K palette |
| Art direction | Aesop | Landing mood and restraint |
| Dashboards | Notion | Incident Command, Trust Centre |
| Landing page | Stripe | Section pacing, one claim per section |
| Micro-interactions | Framer | Sliders, toggles, agent step reveal |

### 12.3 UX principles → rules

| Principle | Rule |
|---|---|
| Jakob's Law | Map controls top-right, legend bottom-left, search top-left; standard tables and drawers |
| Hick's Law | One primary button per screen; advanced options in a disclosure |
| 60-30-10 | 60 % neutral surface, 30 % ink/secondary text, 10 % AQI colour + one accent |
| Von Restorff | Only the current NAQI and the leading hypothesis are coloured |
| Aesthetic-Usability | Tight spacing grid, tabular numbers, aligned columns |
| Peak-End | Demo peak = optimiser run; end = verified-improvement card |
| Zeigarnik | Incident progress rail: detected → investigated → approved → acting → verified |

### 12.4 Type

| Role | Family (Fontsource, free) | Size/line | Weight |
|---|---|---|---|
| Display | Bricolage Grotesque Variable | 48/52 desktop, 34/38 mobile | 600 |
| H1 | Bricolage Grotesque Variable | 28/34 | 600 |
| H2 | Geist Variable | 20/28 | 600 |
| Body | Geist Variable | 15/24 | 400 |
| Small | Geist Variable | 13/20 | 400 |
| Numbers | Geist Mono, `tabular-nums` | context | 500 |
| Hindi | Noto Sans Devanagari | +1 px | — |
| Telugu | Noto Sans Telugu | +2 px, line-height +4 | — |

No Inter, no Instrument Serif, no negative letter-spacing, no all-caps labels, italics only for quotations.

### 12.5 Colour tokens

Authority app = **ink** (dark); citizen app and landing body = **paper** (light).

| Token | Ink | Paper |
|---|---|---|
| `--bg` | #0F1214 | #F5F3EE |
| `--surface` | #161A1D | #FFFFFF |
| `--surface-2` | #1D2226 | #ECE9E2 |
| `--line` | #283035 | #DDD8CE |
| `--text` | #E9E7E2 | #16191B |
| `--text-2` | #9AA4AA | #5D666B |
| `--accent` | #6E93FF | #2F5BD9 |
| `--ai` (AI-generated label text) | #B9C6FF | #3F4FA8 |

AQI bands — the only colour scale, used only for data (map, legend, gauges, NAQI chips, forecast bands), always with the band name:

| Band | Range | Fill | Text on it |
|---|---|---|---|
| Good | 0–50 | #55A84F | #0F1214 |
| Satisfactory | 51–100 | #A3C853 | #0F1214 |
| Moderate | 101–200 | #FFF833 | #0F1214 |
| Poor | 201–300 | #F29C33 | #0F1214 |
| Very Poor | 301–400 | #E93F33 | #FFFFFF |
| Severe | 401–500 | #AF2D24 | #FFFFFF |

Data-origin badge (text + glyph, never colour alone): Observed ● · Modelled ◐ · Forecast ◔ · Interpolated ◌ · Simulated ◇ "Simulated" · Replay ⟲ "Replay". Status (incident, sensor health) = icon + word in neutral colours; never reuse AQI colours.

### 12.6 Space, shape, backgrounds

- 4-point grid: 4, 8, 12, 16, 24, 32, 48, 64. Radius 6 (inputs, chips), 10 (cards, drawers); no pills except the NAQI chip.
- No container borders by default: separate with surface steps and space; 1 px `--line` only for tables and inputs. No shadows on ink; one soft shadow for floating panels on paper.
- Textured backgrounds, never gradients: landing hero = desaturated cloudy-sky photo behind the 3D scene; authority header strip = faint contour lines (SVG, 6 %); Trust Centre = blueprint grid (4 %); citizen cards = paper texture (3 %); forecast panel = thermal field drawn from the forecast data itself.

### 12.7 Motion and 3D

- Motion for React; 120–240 ms ease-out; page transitions 280 ms fade + 8 px rise; Lenis smooth scroll on the landing only. No bounce, no looping decoration, no glow, no parallax on authority screens.
- Agent steps appear **only when their SSE event arrives**.
- Map: wind particles (leaflet-velocity) and plume cone are the only moving layers.
- Landing 3D: React Three Fiber point cloud of Hyderabad (≤ 8k points desktop, ≤ 2k mobile) coloured by live ward NAQI, drifting with the real wind; lazy chunk, DPR ≤ 1.5, paused off-screen, still image when WebGL is missing or reduced motion is set.

### 12.8 Screens

| Screen | App | Layout | Primary action | Bright moment |
|---|---|---|---|---|
| Landing | D | Full-bleed 3D, five short sections (What · Where · Why · Next · Do), portal cards, footer | Open the city map | City cloud recolouring as live NAQI loads |
| City Map | C | Map 100 %, left rail (search, layers), right drawer, top KPI strip | Open incident | New hotspot pulses once |
| Agent Command Center | C | Agent graph left, live evidence feed right, hypotheses bottom | Approve findings | Leading-hypothesis card resolving |
| Forecast & Early Warning | C | Chart with p10–p90 band + CAMS + persistence; episode card; ward list | Issue advisory | Threshold crossing marker |
| Mitigation Studio | C | Actions with editable assumptions left, scenario chart right, budget on top | Assign portfolio | Forecast curve dropping when optimiser runs |
| Incident Command | C | Status board, drawer with timeline, assignments, verification | Close / reopen | Verified-improvement card |
| Trust & Model Centre | C | Data sources · Models · Evaluation · Limitations | — | Model vs CAMS error comparison |
| Onboarding | D | 3 steps: location, language, alerts | Continue | — |
| My Air | D | Big NAQI number + band, forecast strip, best time outside, precautions | Turn on alerts | NAQI number in band colour |
| Alerts & Routes | D | Alerts list; route map with two routes | Start route | Lower-exposure route |
| Report & Ask | D | Camera-first report; voice assistant; ward report card | Submit report | Report linked to an active incident |

Every screen: loading skeleton, empty, error with retry, stale-data banner, success.

### 12.9 Avoid (reject in review)

Purple or gradient backgrounds · gradient text · glow · glossy blobs · emoji in navigation · pill badges/tags everywhere · eyebrow labels · ALL-CAPS subtitles · tiny caps labels · negative kerning · excessive italics · Instrument Serif · Inter · icon-in-a-box feature cards · generic stat banners · fake reviews · centring everything · squircles · bordered containers everywhere · too many dividers · section numbering · periods in titles · dithering · ASCII art · too many shades/opacities · over-detailed UI · redundant text · hype words.

### 12.10 Quality bar

Tested at 360, 768, 1440 px on Chrome and Edge (Playwright projects `chromium`, `msedge`, `mobile-chrome`) · touch targets ≥ 44 px · visible focus ring · WCAG AA contrast · labels on inputs · `prefers-reduced-motion` respected · LCP < 2.5 s on a mid-range phone · three.js, Leaflet, charts and PDF in lazy chunks · numbers always with unit and age ("PM2.5 142 µg/m³ · 12 min ago").

## 13. Demo (5 minutes, replay mode, cold start)

| Time | Screen | Beat |
|---|---|---|
| 0:00–0:30 | City Map | Spike appears; provenance chip shows source + age |
| 0:30–1:20 | Command Center | Agents run live: sensor check, wind + back-trajectory, upwind roads/construction, FIRMS shows no fire |
| 1:20–2:00 | Command Center | Leading hypothesis, alternatives, evidence for/against, strength |
| 2:00–2:40 | Forecast | 24 h curve + interval, episode probability, metrics vs CAMS |
| 2:40–3:40 | Mitigation Studio | Budget → optimiser portfolio; compare with a second budget |
| 3:40–4:30 | Approve → phone | Telugu alert on a phone; citizen photo report joins the incident |
| 4:30–5:00 | Incident Command | Post-action readings vs a comparison ward (labelled replay) |

## 14. Definition of Done

A feature is done when: it is reachable from the UI (or, for backend, an endpoint + test); inputs, outputs, units and sources are documented; loading, empty, stale and error states are handled; observed / modelled / interpolated / simulated values look different; model outputs show a metric or uncertainty; it has a repeatable test or replay scenario; it works on Chrome, Edge and a 360 px screen; and its owner can explain the method and limits in two sentences.
Progress files track every feature as **Working / Partial / Mocked / Not built**, checked in the running app.

A **part is COMPLETE** when every task in its laptop spec marked *Required* is Working, its own tests pass, its progress file is final, and its completion checklist (end of each laptop spec) is ticked.

## 15. Git workflow

### 15.1 Setup (one person, before H0, ~15 min)

1. Create GitHub repo `vayunetra`; add the four GitHub accounts as collaborators.
2. Unzip the kit: commit **only** `docs/` and a `.gitignore` (`starter/`, `.env`, `.env.*`, `node_modules/`, `dist/`, `__pycache__/`, `.venv/`, `*.joblib` over 50 MB, `.DS_Store`) to `main`. Push.
3. Create the four branches from that commit and push them: `feat/data`, `feat/intel`, `feat/authority`, `feat/citizen`.
4. On each machine: clone, check out the part's branch, set `git config user.name` / `user.email` to that part's GitHub account, and copy the kit's `starter/` folder into the clone (it stays untracked).
5. Get free keys (OpenAQ, FIRMS, Gemini, Groq), create one Supabase project, share keys privately. Never commit keys.

### 15.2 While building

- Commit after every task (`feat(data): …`, `feat(intel): …`, `feat(authority): …`, `feat(citizen): …`); push at least every 45 minutes to your own branch only.
- No merges and no pulls from other branches until your part is COMPLETE.

### 15.3 Merging when a part is COMPLETE

1. The owner ticks the completion checklist, pushes, and opens a pull request `feat/<part> → main` titled "Part <X> complete".
2. Laptop 3 (D) merges it with `--no-ff` after checking the PR only touches that part's folders. Parts merge in whatever order they finish; folders never overlap, so merges are conflict-free.
3. After **all four** are merged, laptop 3 runs **Integration** (laptop 3 spec §I): mount B's router into A's app, switch `PORTS_MODE=inproc`, register B's event handler on A's bus, add root workspace and Vercel routing, point both apps at one origin, run end-to-end tests, tag `v1-integrated`.
4. After integration, fixes go on short branches `fix/<part>-<topic>` with PRs merged by laptop 3.

## 16. Schedule

Deadline Mon 06:00 IST. Starting Sat 22:30 gives **31.5 hours**; if you start at another time, shift every row by the same amount.

| Hour | Clock (H0 = Sat 22:30) | Laptop 1 · A | Laptop 1 · B | Laptop 2 · C | Laptop 3 · D |
|---|---|---|---|---|---|
| H0–H2 | 22:30–00:30 | P0 own scaffold | P0 own scaffold, gateway | P0 toolkit + own scaffold | P0 toolkit + own scaffold |
| H2–H11 | 00:30–09:30 | P1 data, NAQI, replay, anomalies, hotspots | P1 tools, evidence, attribution, LangGraph | P1 map, Command Center, forecast | P1 onboarding, My Air, alerts, PWA, landing |
| H11 | 09:30 | 15-min call: each shows its P1 exit check; contract mismatches fixed and logged | | | |
| H11–H19 | 09:30–17:30 | P2 forecast, baselines, episodes, trust | P2 optimiser, verifier, reporter, RAG, verification | P2 mitigation, incidents, trust | P2 report, assistant, routes, report card |
| H19–H21 | 17:30–19:30 | P3 completion → PR | P3 completion → PR | P3 completion → PR | P3 completion → PR; merge PRs as they arrive |
| H21–H23 | 19:30–21:30 | Support integration | Support integration | Fix live-mode issues | **Integration** + deploy |
| H23–H26 | 21:30–00:30 | Hardening, demo reset | DEMO_MODE cache, fallbacks | Playwright, polish | Full test run, fixes |
| H26–H28 | 00:30–02:30 | PPT (12 slides, §17) | Rehearse demo twice | Record 5-min video + backup | README, screenshots |
| H28–H30 | 02:30–04:30 | PPT final | Agent eval numbers into PPT | Edit video | Tag `v1.0`, push to submission repo |
| H30.5 | **05:00** | **Submit everything** | | | |

Claude usage: account 1 carries A + B, account 2 carries C + D. Keep prompts phase-scoped, use `/compact` when context grows, use a smaller model for routine edits, and if one account hits its limit the person reviews and tests instead of waiting. Take staggered 2-hour naps between H12 and H19, one person at a time.

Cut order if behind: (1) everything marked *Stretch*; (2) routes and report card; (3) policy comparison; never cut: replay → anomaly → incident → Command Center → hypotheses → forecast + episode → optimiser → approve → Telugu alert → verification → Trust Centre metrics.

## 17. PPT outline (12 slides)

1. VayuNetra — from pollution monitoring to environmental action
2. Problem: AQI apps say *what*, not *why* or *what to do*
3. The loop: Monitor → Investigate → Predict → Mitigate → Verify
4. Architecture and data sources
5. Agent graph: 8 agents, verifier, human approval
6. Evidence-weighted attribution: hypotheses, evidence for/against, ranges
7. Forecast and early warning: metrics vs CAMS and persistence
8. Budget optimiser and scenarios
9. Verification: difference-in-differences closes the loop
10. Citizen experience: Telugu alerts, reports, voice
11. Trust: provenance, simulated-data labels, limitations
12. Impact, scalability, future scope (graph neural networks, HYSPLIT, satellite CV, more cities) and team
