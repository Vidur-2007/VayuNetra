# Laptop 1 — Part A (Data & ML) and Part B (AI Intelligence)

Two clones, two Claude Code terminals, two branches, two GitHub identities:

| | Part A | Part B |
|---|---|---|
| Clone | `~/vayunetra-a` | `~/vayunetra-b` |
| Branch | `feat/data` | `feat/intel` |
| Folder | `services/api/`, `ml/`, `data/{geo,replay,history,snapshots,fixtures}/`, `supabase/migrations/00xx_*` | `services/intel/`, `data/{synthetic_events,regulations,actions,agent_eval}/`, `supabase/migrations/10xx_*` |
| Dev server | `uvicorn vayunetra_api.main:app --port 8000` | `uvicorn vayunetra_intel.dev_app:app --port 8001` |
| Starter folders to read | `starter/04-backend-core-ai-gateway`, `starter/05-ml-training-pipeline` | `starter/04-backend-core-ai-gateway` |
| Progress file | `docs/progress/A.md` | `docs/progress/B.md` |

Read the master spec first (§2 principles, §4 isolation, §7 contract, §8 API, §9 database and ports). Adapt anything useful from `starter/` (rename everything to VayuNetra, restyle, never commit `starter/`). Tasks marked **R** are required for completion; **S** are stretch.

---

# Part A — Data & ML

A gives everyone trustworthy numbers: readings with provenance, NAQI, forecasts with intervals, episodes, anomalies, hotspots, evaluation metrics, and a replay mode that makes the demo reproducible.

## A-P0 · Own scaffold (H0–H2)

| # | Task | R/S |
|---|---|---|
| A0.1 | `services/api` Python package `vayunetra_api`: `core/{config,db,errors,ratelimit,clock,events}.py` (pydantic-settings, SQLAlchemy 2 + psycopg, virtual clock for replay, in-process event bus `emit/on`), `main.py` (CORS for :5173 and :5174, `/api/health`), `schemas.py` with every Pydantic model in master §7 that A returns, `pyproject.toml` or `requirements.txt`, `.env.example` (names only) | R |
| A0.2 | `supabase/migrations/0001_core.sql`: PostGIS, pgvector, A's tables (master §9.1) with provenance columns and indexes `(station_id, pollutant, observed_at)` | R |
| A0.3 | Every A endpoint in master §8.1 stubbed from `data/fixtures/*.json` that match the contract exactly; `tests/test_contract.py` validates every fixture against the schemas | R |
| A0.4 | `vayunetra_api/engines/ports_impl.py` with the master §9.2 function signatures (raising `NotImplementedError` until filled) | R |

Exit: `uvicorn` serves every A endpoint from fixtures; `pytest` green.

## A-P1 · Real data and the event (H2–H11)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| A1 | Geo layer: GHMC wards GeoJSON with population; OSM features via Overpass pre-fetched into `data/geo/*.geojson`; `/api/meta/*` | 140, 143, 263 | R | Layers served from files/DB |
| A2 | Ingestion (APScheduler hourly + on start): OpenAQ stations/readings; Open-Meteo weather and CAMS grid (pm25, pm10, no2, so2, co, o3, nh3, aod, dust); FIRMS fires 24 h over Telangana; full provenance per row | 1–15, 131, 136 | R | Rows in DB with provenance |
| A3 | Snapshots: last good response per provider; on failure serve snapshot with `provenance.stale=true` | 322 | R | Network off → endpoints still answer, marked stale |
| A4 | NAQI engine per master §11 incl. sufficiency; station and ward NAQI; `/api/air/now`, `/api/air/stations`, `/api/air/wards` | 1, 320 | R | Unit tests on CPCB examples pass |
| A5 | Sensor simulator: 12 low-cost sensors around wards with noise, drift and one flatline, `kind='simulated'`; health checks (flatline, range, drift, neighbour agreement, stale) | 151–160, 173 | R | `/api/air/stations` shows health; simulated flagged |
| A6 | Replay: build `data/replay/diwali_2025` (night spike) and `bhogi_2026` (morning bonfires) from Kaggle/archive history, plus one clearly labelled synthetic construction spike in a single ward; `/api/replay/*`; all replay rows `origin='replay'` | 321 | R | Start + step advances readings hour by hour |
| A7 | Anomaly engine: robust z-score (72 h rolling median/MAD) + Isolation Forest on multi-pollutant vectors; event needs ≥ 2 agreeing sources or one reference station; severity; separates sensor faults; writes `pollution_events`; `emit('pollution_event', event)` | 166–176 | R | Diwali replay produces exactly one event; injected fault produces none |
| A8 | `/api/stream` SSE: `pollution_event`, `naqi_updated`, `replay_tick`; `/api/events/recent` | 60, 180 | R | B's http adapter and the frontends receive events |
| A9 | Hotspots: 1 km IDW grid from stations + CAMS; DBSCAN on cells above Poor; exposure priority = severity × duration × population × sensitive-site factor; `/api/hotspots`, `/api/air/grid` | 46–60, 334 | R | Hotspots with factors served |
| A10 | Fill `ports_impl.py` for every function available so far; document in `docs/contract-notes/A.md` | — | R | B can switch to `PORTS_MODE=http` |

Exit: replay `diwali_2025` → event emitted and visible on `/api/stream`; every §8.1 endpoint returns real (or replay) data with provenance.

## A-P2 · Forecast and evaluation (H11–H19)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| A11 | Training data: Kaggle India 2015–2020 Hyderabad stations + Open-Meteo archive weather + CAMS archive → `ml/build_dataset.py` → parquet | — | R | ≥ 2 years hourly for ≥ 3 stations |
| A12 | Forecast: LightGBM quantile (p10/p50/p90) for PM2.5 and PM10 at 1, 6, 12, 24 h (+ 3-day daily); features: lags 1–48 h, rolling stats, weather forecast, hour/weekday/month, festival flags (Diwali, Bhogi, Holi, New Year, Dussehra), CAMS forecast. Chronological split; exclude 2020 lockdown months from test | 61–75, 337 | R | Models saved; metrics computed |
| A13 | Baselines (persistence, CAMS); MAE, RMSE, bias, p10–p90 coverage per horizon and station → `model_metrics`; where the model loses to CAMS, serve CAMS and say so in provenance | 295–296, 327 | R | `/api/trust/metrics` real |
| A14 | Serving `/api/forecast` for stations and wards with live features; CAMS fallback (labelled) if history < 48 h | 64 | R | Real curves for demo wards |
| A15 | Episodes: P(NAQI > 200 in 24 h), start, peak, duration, affected wards; graded stage I–IV from forecast NAQI; `/api/episodes` | 74, 329, 338 | R | Diwali episode appears during replay |
| A16 | Weather-normalised trend (random-forest deweathering) + `ward_series`, `weather_normalised` port functions | 336 | R | Tested function |
| A17 | Wind field (0.1° u/v grid) for leaflet-velocity `/api/weather/wind-field` | 326 | R | Particles render |
| A18 | Anomaly and episode evaluation on injected events → `model_metrics` | — | R | Precision/recall stored |
| A19 | `/api/trust/sources` (provider, last success, freshness, simulated flag, licence) | 332 | R | Real values |
| A20 | SHAP top drivers per forecast (`explain=true`) | 280 | S | Drivers returned |
| A21 | Weekly backtest + drift series | 328 | S | Stored metrics |
| A22 | Sensor placement suggestions (greedy coverage) | 309 | S | Endpoint returns candidates |

## A-P3 · Completion (H19–H21)

`scripts/demo_reset.py` in `services/api/scripts/` (clears A's replay state, loads `diwali_2025`, warms snapshots) · `/api/air/now` < 300 ms cached · all R tasks Working · `pytest` green · progress final.

### Part A completion checklist
- [ ] Every endpoint in master §8.1 returns contract-exact JSON with provenance
- [ ] Replay `diwali_2025` emits one `pollution_event` on the bus and `/api/stream`
- [ ] NAQI matches CPCB examples in tests
- [ ] Forecast metrics vs persistence and CAMS stored and served
- [ ] Every port function in master §9.2 implemented in `ports_impl.py`
- [ ] Works with network off (snapshots, stale flags)
- [ ] `pytest` green; `docs/progress/A.md` final
→ Open PR `feat/data → main` titled "Part A complete".

---

# Part B — AI Intelligence

B turns an event into an investigation, ranked probable sources with evidence, a feasible action portfolio, an approved plan, alerts in three languages, and a verified outcome.

## B-P0 · Own scaffold (H0–H2)

| # | Task | R/S |
|---|---|---|
| B0.1 | `services/intel` Python package `vayunetra_intel`: `config.py`, `db.py`, `schemas.py` (master §7 models B returns or consumes, copied exactly), `api.py` exporting `router = APIRouter(prefix='/api')`, `dev_app.py` (FastAPI app mounting `router`, CORS for :5173 and :5174, port 8001), `pyproject.toml`/`requirements.txt`, `.env.example` | R |
| B0.2 | `ports.py` with master §9.2 signatures and three adapters `stub` (own fixtures in `services/intel/fixtures/`), `http` (A's API on :8000), `inproc` (imports `vayunetra_api.engines.ports_impl`, used only after integration); `PORTS_MODE` env | R |
| B0.3 | `supabase/migrations/1001_intel.sql`: B's tables (master §9.1), no cross-part foreign keys | R |
| B0.4 | LLM gateway `ai/gateway.py` per master §6.2 with providers `gemini.py`, `groq.py`, prompt files `ai/prompts/*.md`, cache, call log, `DEMO_MODE`; PII masking helper | R |
| B0.5 | Every B endpoint in master §8.2 stubbed with fixtures; `tests/test_contract.py` | R |

Exit: `dev_app` serves every B endpoint from fixtures; `pytest` green with LLM providers mocked.

## B-P1 · Investigation loop (H2–H11)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| B1 | Tools `tools/*.py` (typed functions returning data + `Evidence[]` with provenance, all via `ports`): `get_readings`, `get_naqi`, `get_station_health`, `get_weather`, `get_wind`, `back_trajectory` (6–12 h simple advection on hourly winds), `nearby_features`, `get_fires`, `traffic_load` (simulated, labelled), `citizen_reports_near`, `forecast`, `episode_risk`, `find_hotspots`, `search_regulations` | 16–30, 77–78, 101, 130, 324–325 | R | Each tool tested with stub ports |
| B2 | Evidence fusion `engines/evidence.py` (deterministic): PM2.5/PM10 ratio (> 0.6 combustion, < 0.4 coarse dust); NO2 + CO co-rise with rush-hour timing (traffic); SO2 rise + industrial zone in upwind sector (industry); construction ≤ 1.5 km upwind + coarse PM (construction dust); FIRMS fire upwind ≤ 24 h + CO (burning); citizen reports ≤ 2 km; high AOD + regional rise without local trigger (regional transport); dust field (natural dust). Each signal → `Evidence` with `supports`/`contradicts` | 16, 30, 318–319 | R | Same input → same scores; one test per category |
| B3 | Attribution `engines/attribution.py`: XGBoost on `data/synthetic_events/` (generator `make_events.py`, 3 000 labelled events with realistic noise); ranking = calibrated blend of evidence score and classifier probability; contribution as a **range**; strength low/medium/high; `missing` list; SHAP top features; top-1/top-3 accuracy → `intel_metrics` | 31–45 | R | Accuracy stored |
| B4 | LangGraph graph `agents/graph.py` exactly as master §6.1: `InvestigationState` (Pydantic), parallel branches (Send), conditional edges, verifier loop ≤ 2, `interrupt` before approval, Postgres checkpointer; every step persisted to `agent_steps` and pushed to the investigation SSE | 310, 316 | R | Injected event runs to `awaiting_approval` with ranked hypotheses |
| B5 | Event intake: `on_pollution_event(event)` opens/updates an incident (dedupe same ward + pollutant within 3 h) and starts a run; wired to `/api/intel/dev/inject-event` (stub mode) and to A's `/api/stream` subscriber (http mode) | 323 | R | One incident per event |
| B6 | Incident and investigation APIs incl. SSE stream with heartbeat; `/api/intel/stream` | 246, 317 | R | Frontends can follow a live run |
| B7 | Action catalogue `data/actions/actions.json` — 14 actions (water sprinkling, construction covers/halt, mechanised sweeping, no-idling zone, traffic diversion, heavy-vehicle restriction, waste-burning patrol, garbage pickup drive, industrial inspection, industrial shift change, open-burning ban notice, school outdoor-activity advisory, public advisory, PUC checks) with effect ranges, ₹ cost, lead time, department; every number `is_assumption` with a `note` on its basis | 211–225 | R | `/api/mitigation/actions` |
| B8 | Scenario engine `engines/mitigation.py`: immediate impact = Σ contribution range × effect range × current PM2.5 (interval arithmetic); forecast impact scales p10/p50/p90 over the action's active hours; NAQI after via band helper; `/api/mitigation/simulate` | 226–236 | R | Consistent ranges |

Exit: injected Diwali event → incident → live SSE run → `awaiting_approval` with hypotheses, evidence for/against, missing evidence; simulate returns ranges. Switch to `PORTS_MODE=http` as soon as A10 is pushed and A's dev server runs.

## B-P2 · Decisions (H11–H19)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| B9 | Optimiser `engines/optimiser.py` (PuLP): maximise expected PM2.5 reduction or protected exposure (reduction × population × sensitive weight) subject to budget, max lead time, department capacity, exclusivity; include greedy comparison; `/api/mitigation/optimise` | 237–239, 330 | R | Two budgets → two feasible, different portfolios |
| B10 | Verifier rules: ≥ 2 independent evidence kinds per hypothesis; every number in text must exist in evidence; LLM wording check (no "caused by", no facility names); loop back on failure | — | R | Bad claim triggers a loop |
| B11 | Approval → resume graph → assignments → reporter: markdown plan with regulation citations; alerts en/hi/te (LLM translation + fixed glossary check); `/api/incidents/{id}/approve|assign|close` | 245, 255, 276–279 | R | Report + three alerts after approval |
| B12 | RAG `rag/`: ingest text of CPCB NAAQS 2009, CPCB NAQI technical document, WHO 2021 AQG summary, CAQM GRAP schedule, NCAP / Hyderabad clean-air action plan (download PDFs into `data/regulations/`, keep source URLs); 800-token chunks; Gemini embeddings; pgvector cosine; citations always include title + URL | 343 | R | 15 test questions cite correctly |
| B13 | Alerts `/api/alerts`; Web Push with VAPID (pywebpush) `/api/push/subscribe`; push on approval | 192–193 | R | Phone receives Telugu alert |
| B14 | Verification `engines/verification.py`: difference-in-differences with best-matched control ward (pre-period correlation) + bootstrap CI; raw before/after; weather-normalised trend via ports; warnings when no control or < 24 h post-data; replay supplies post-action data, labelled | 240, 298, 335 | R | Effect + CI + warnings |
| B15 | Daily brief `/api/brief/today` | 342 | R | Cited one-pager |
| B16 | Assistant `/api/assistant/ask` (SSE) with the same tools, en/hi/te, cites tools/evidence | 271–275, 284 | R | "Why did the air get worse in Kukatpally?" answered with citations |
| B17 | Citizen reports `/api/reports`: Supabase storage upload, EXIF stripped, consent required, Gemini vision label + confidence, duplicate clustering (≤ 300 m, ≤ 2 h), link to open incident | 135, 209–210, 339, 345 | R | Report linked to demo incident |
| B18 | Agent evaluation: 20 scripted scenarios in `data/agent_eval/` → tool-selection accuracy, evidence-citation accuracy, unnecessary calls, latency → `/api/intel/metrics` | — | R | Metrics served |
| B19 | MCP server `mcp_server/` (Python MCP SDK, stdio + streamable HTTP) exposing tools read-only | — | S | Works from an MCP client |
| B20 | Langfuse tracing behind an env flag | — | S | Traces visible |

## B-P3 · Completion (H19–H21)

Warm `DEMO_MODE` cache by running the Diwali investigation twice; confirm the run completes with both providers forced to fail (deterministic fallbacks); all R tasks Working; `pytest` green; progress final.

### Part B completion checklist
- [ ] Every endpoint in master §8.2 returns contract-exact JSON
- [ ] Injected (stub) and A-streamed (http) events each open one incident and run the full graph to `awaiting_approval`
- [ ] Approve → report with citations + en/hi/te alerts + web push
- [ ] Optimiser returns LP portfolio with greedy comparison
- [ ] Verification returns effect, CI and warnings
- [ ] Runs end to end with LLMs forced off (`DEMO_MODE` + fallbacks)
- [ ] No number in any LLM text that is absent from evidence (test)
- [ ] `pytest` green; `docs/progress/B.md` final
→ Open PR `feat/intel → main` titled "Part B complete".

## Rules for B

Mask phone numbers and emails before any LLM call; prompts never contain keys. The LLM only selects tools and writes explanations; numeric fields are copied from tool results. Hypothesis text uses "leading hypothesis", "probable", "evidence suggests".
