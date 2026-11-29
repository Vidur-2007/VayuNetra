# Part A · Data & ML — progress

Branch `feat/data-ai` (Part A only; Part B works on `feat/intel`). Status per master §14: **Working / Partial / Mocked / Not built**, checked in the running app.
Last update: 2026-11-29 · **Final (P3).** 21 of 23 required tasks Working; A0.2 and A2 Partial pending credentials (see Open items).

Run: `cd services/api && .venv/Scripts/python -m uvicorn vayunetra_api.main:app --port 8000` · tests: `.venv/Scripts/python -m pytest`

## A-P0 · Own scaffold

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| A0.1 | `vayunetra_api` package: core config/db/errors/ratelimit/clock/events, main (CORS 5173/5174, `/api/health`), schemas, requirements, `.env.example` | R | Working | DB engine is lazy: the API runs without `DATABASE_URL` in fixtures mode |
| A0.2 | `supabase/migrations/0001_core.sql` (PostGIS, pgvector, A tables, provenance columns, indexes) | R | Partial | Written; not yet applied — no Supabase `DATABASE_URL` on this machine. Apply with `scripts/apply_migrations.py` |
| A0.3 | Every §8.1 endpoint served from `data/fixtures/*.json`; `tests/test_contract.py` | R | Working | `DATA_MODE=fixtures` still serves all 22 routes from contract-validated fixtures (for offline frontend work); live mode is the default since P1 |
| A0.4 | `engines/ports_impl.py` with §9.2 signatures | R | Working | All 13 signatures tested against the spec (filled in A10/A16) |

## A-P1 · Real data and the event

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| A1 | Geo layer: GHMC wards + OSM features, `/api/meta/*` | R | Working | 144 GHMC wards (OSM via datameet; 6 missing in source), 5 OSM layers pre-fetched to `data/geo` by `scripts/build_geo.py`. No published ward population: `Ward.population` not served; hotspots use a labelled equal-share estimate |
| A2 | Ingestion: OpenAQ, Open-Meteo weather + CAMS, FIRMS, provenance per row | R | Partial | Open-Meteo weather + CAMS grid (30 cells, 72 h back + forecast) verified live. OpenAQ and FIRMS built and tested on recorded-shape responses only: **no keys yet** (`OPENAQ_API_KEY`, `FIRMS_MAP_KEY`). Postgres write-through built, **not verified**: no `DATABASE_URL` yet. Startup + hourly via APScheduler |
| A3 | Snapshots + stale fallback | R | Working | Every good response saved (runtime cache `services/api/.cache/snapshots`, + `snapshots` table when DB set); on failure: runtime snapshot, then committed golden `data/snapshots`; rows get `provenance.stale=true`, SourceStatus `ok=false`. No secrets in snapshots (tested). Tested with simulated outages |
| A4 | NAQI engine (§11) + station/ward NAQI endpoints | R | Working | CPCB formula with published integer edges, 24 h (≥16 h) / max 8 h (≥6 h) averaging, sufficiency; worked-example + breakpoint + monotonicity tests. Ward NAQI = IDW of healthy reference stations ≤10 km, else CAMS grid station (`modelled`). `/api/air/now`, `/stations`, `/wards` live (~1 ms). **Known limitation:** with no OpenAQ key every ward is CAMS-only and CAMS O3 over Hyderabad reads high (~130 µg/m³ max-8h), so NAQI is O3-dominated "moderate"; labelled modelled / not bias-corrected |
| A5 | Sensor simulator + health checks | R | Working | 12 simulated PM sensors (farthest-point placement, deterministic noise, per-sensor gain; `sim-07` drifts, `sim-11` flatlines), always `origin=simulated`, `is_simulated=true`, stale if their truth is stale. Health: offline / stale / flatline / drift (ratio to neighbours, range) / ok, on every non-grid station. Simulated sensors never enter ward NAQI. A flat gas channel (CO at 2 decimals) does not mark a station unhealthy |
| A6 | Replay episodes + `/api/replay/*` | R | Working | All three built: `diwali_2025` and `bhogi_2025` from real CPCB station history (14 stations, `data/history`) + ERA5 + CAMS archive; `construction_synthetic` labelled synthetic. **`bhogi_2026` renamed `bhogi_2025`**: 2026 is not in the public archive. Every row `origin=replay`; start/step reveal hour by hour |
| A7 | Anomaly engine → `pollution_event` | R | Working | Robust z + Isolation Forest, sensor faults separated (PM health, PM2.5 > PM10; gas-only jumps without PM co-rise need a second source), confirmation, one event per episode (city-scale merge 40 km / 12 h), level-based severity. **Diwali 2025 replay → exactly one event** (onset 18:30 IST, escalates to critical, 13 stations); Bhogi → one; synthetic → one; injected faults → none |
| A8 | `/api/stream` SSE + `/api/events/recent` | R | Working | `pollution_event` (from A7), `naqi_updated` (`{at, wards: WardNaqi[]}` after every pipeline run) and `replay_tick` on the bus → SSE (heartbeat 15 s); `/api/events/recent` from the store. Tested end to end through the SSE generator during a replay |
| A9 | Hotspots (IDW grid + DBSCAN), `/api/hotspots`, `/api/air/grid` | R | Working | 461 cells at 0.01° inside GHMC; IDW of healthy stations (simulated at half weight) + CAMS background (weighs like a station 4 km away); interval from leave-one-out error, ±40 % where CAMS-only. DBSCAN (1.5 km, ≥ 3 cells above Poor); severity from the worse of PM2.5/PM10; exposure_priority = product of severity × duration × population_est × sensitive-site factors (OSM schools/hospitals); tracked across hours (stable id, duration). Synthetic construction replay → one tracked hotspot. ~70 ms per grid |
| A10 | Fill `ports_impl.py`; document in contract-notes | R | Working | All 13 ports live (`weather_normalised` in A16). Additive `GET /api/ports`, `POST /api/ports/{name}` run the same functions for B's `PORTS_MODE=http`. Documented in contract-notes |

## A-P2 · Forecast and evaluation

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| A11 | Training dataset (Kaggle + archive weather + CAMS) | R | Working | Kaggle needs a login, so the same CPCB data comes from the public Vonter/india-cpcb-aqi archive (15-min, 2019–2025, 14 Hyderabad stations, read by HTTP range: ~6 s/year), **timestamps corrected from IST to UTC**, + ERA5 weather + CAMS history (Aug 2022+) → `data/history/panel.parquet` (857 k station-hours) |
| A12 | LightGBM quantile forecast PM2.5/PM10 | R | Working | `ml/train_forecast.py`: 36 models (PM2.5, PM10 × 1/6/12/24/48/72 h × p10/p50/p90), lags, rolling stats, ERA5, CAMS, IST time, 5 festival flags; chronological split (train 2019–2023 excl. 2020 lockdown, valid 2024-H1, test 2024-07..2025-12). Test MAE PM2.5 24 h 7.7 vs persistence 9.5 vs CAMS 16.8; coverage 0.79–0.84. Persistence wins only PM2.5 1 h (4.1 vs 4.3). Models in `ml/models/forecast` (7 MB) |
| A13 | Baselines + metrics → `model_metrics` | R | Working | MAE, RMSE, bias vs persistence and vs CAMS + p10–p90 coverage per pollutant × horizon (78 rows) in `ml/models/forecast/metrics.json`, served by `/api/trust/metrics`, written to `model_metrics` at startup (DB write unverified: no `DATABASE_URL`). Serve rule: CAMS wherever the model's MAE is worse; currently the model wins every horizon |
| A14 | `/api/forecast` serving + CAMS fallback | R | Working | Trained model served for stations and wards (nearest healthy reference station ≤ 10 km with ≥ 36 of 48 h history), features built from the store exactly as in training, hourly points interpolated between trained horizons, baselines (CAMS, persistence) in every point. CAMS fallback (bias-corrected with test-set observed/CAMS ratios, labelled) without history — the live case until OpenAQ is keyed. ~300 ms per ward |
| A15 | Episodes + graded stage, `/api/episodes` | R | Working | P(NAQI > 200 in 24 h) from the trained NAQI forecast (PM sub-indices, 24 h running means), start, peak, duration, GRAP stage I–IV; wards with P ≥ 0.10. **Diwali replay:** none at noon IST, P 0.57 stage I at 21:00 IST, P 1.0 stage II (peak ~312) at 23:00 IST around Sanathnagar — matching the observed 24 h NAQI 322 there while other stations stayed Moderate |
| A16 | Weather-normalised trend + `ward_series`, `weather_normalised` ports | R | Working | Random-forest deweathering (`ml/train_deweather.py`, OOB R² PM2.5 0.41, PM10 0.63): each hour re-predicted with 100 ERA5 weather draws from the same month and IST hour + the hour's residual; p10–p90 over draws. Both ports live; all 13 §9.2 ports now implemented |
| A17 | Wind field for leaflet-velocity | R | Working | Live from the Open-Meteo 0.1° grid (or replay archive), U/V 6 × 5. Particle rendering to be confirmed by Part C |
| A18 | Anomaly and episode evaluation | R | Working | `ml/evaluate_detectors.py` on real 2025 CPCB history → `ml/models/evaluation.json`, served in `/api/trust/metrics`. **Anomaly:** 30 windows with injected spikes and sensor faults: recall 0.97, precision 0.76 (9 fault-induced events: 5 CO jumps coinciding with a real PM co-rise, 2 PM2.5>PM10 at a station without PM10, 2 flatline cases not yet explained); 0.09 events per station-day on unlabelled real history. **Episode:** 1,402 station forecasts (test period, every 4th day): precision 1.0, recall 0.4 (4/10 exceedances), Brier 0.0073 vs base rate 0.0071 — no probabilistic skill over climatology for these rare events |
| A19 | `/api/trust/sources` real values | R | Working | Live from ingestion status: provider, last success, freshness, simulated flag, licence, ok (false when stale or key missing) |
| A20 | SHAP drivers (`explain=true`) | S | Working | LightGBM `pred_contrib` (TreeSHAP) of the p50 24 h model, top 5 by impact (µg/m³) |
| A21 | Weekly backtest + drift | S | Not built | Skipped (stretch) |
| A22 | Sensor placement suggestions | S | Working | Greedy max coverage of `population_est` on the 1 km grid (3 km discs, healthy stations already cover theirs); additive `GET /api/air/placement?k=` |

## A-P3 · Completion

| Item | Status |
|---|---|
| `services/api/scripts/demo_reset.py` | Working — warms snapshots (copied to committed golden `data/snapshots`), ensures `diwali_2025` is built, stops any replay and starts `diwali_2025` on the running API (clock 2025-10-20 06:30 UTC) |
| Network off | Verified: server started with all outbound traffic blocked and an empty runtime cache; every §8.1 endpoint answered 200 from golden snapshots, values `stale: true` (incl. forecasts), all providers `ok: false` |
| `/api/air/now` < 300 ms cached | Yes — ~2.5 ms (by ward id and by lat/lng) |
| All R tasks Working | **No: 2 of 23 Partial**, both only because no keys/database exist on this machine: A2 (OpenAQ + FIRMS untested live; DB write-through unverified) and A0.2 (migration not applied to Supabase) |
| `pytest` | Green — 252 passed |

## Completion checklist
- [x] Every endpoint in master §8.1 returns contract-exact JSON with provenance (live and replay; verified over HTTP, no fixture data)
- [x] Replay `diwali_2025` emits one `pollution_event` on the bus and `/api/stream` (verified over HTTP SSE: 1 event at the 18:30 IST onset, escalating to critical)
- [x] NAQI matches CPCB examples in tests (worked examples, every band edge, monotonicity, averaging rules)
- [x] Forecast metrics vs persistence and CAMS stored and served (`ml/models/forecast/metrics.json` → `/api/trust/metrics`; the `model_metrics` DB write is built but unverified without `DATABASE_URL`)
- [x] Every port function in master §9.2 implemented in `ports_impl.py` (13/13, also over `POST /api/ports/{name}`)
- [x] Works with network off (golden snapshots, stale flags)
- [x] `pytest` green; `docs/progress/A.md` final

## Open items (need credentials, not code)
1. `OPENAQ_API_KEY` → live ground stations (A2); turns live-mode NAQI from CAMS-only to station-based and lets forecasts use the trained model live.
2. `FIRMS_MAP_KEY` → live fires (A2).
3. `DATABASE_URL` → `scripts/apply_migrations.py` (A0.2) and verification of the write-through (A2, A13).
