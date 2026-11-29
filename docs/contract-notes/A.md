# Part A · contract notes

What Parts B, C and D need to know about the Data API beyond master §7–§9. Additive changes only.
Part A's branch is **`feat/data-ai`** (the master spec's `feat/data`). Read from another branch with:
`git fetch && git show origin/feat/data-ai:docs/contract-notes/A.md`

## Running A's dev server (laptop 1)

```bash
cd services/api
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt   # once (macOS/Linux: .venv/bin/python)
cp .env.example .env                                                              # once; keys optional, see below
.venv/Scripts/python -m uvicorn vayunetra_api.main:app --port 8000
```
OpenAPI docs: http://127.0.0.1:8000/docs. On Windows use `127.0.0.1`, not `localhost` (localhost adds ~200 ms).
CORS allows `http://localhost:5173`, `:5174` and their `127.0.0.1` forms.

`DATA_MODE=live` (default) ingests on start (~1 min in the background) and then hourly. Until the first run finishes,
data endpoints answer 503 `no_data`. `DATA_MODE=fixtures` serves the P0 fixtures only (offline frontend work).

Keys in `services/api/.env` (never committed): `OPENAQ_API_KEY` (ground stations), `FIRMS_MAP_KEY` (fires),
`DATABASE_URL` (Supabase write-through). Without them the API still runs: CAMS grid + simulated sensors, no fires.

## For Part B: ports are live — switch to `PORTS_MODE=http`

All 13 §9.2 functions are implemented in `vayunetra_api/engines/ports_impl.py`.
For http mode A adds one **additive dev endpoint** that runs exactly those functions:

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/ports` | — | `[{ name, params, live }]` |
| POST | `/api/ports/{name}` | the function's keyword arguments as JSON (`at` as ISO 8601) | its return value as JSON (`replay_clock` → `{ "now": iso }`) |

Errors: unknown function or id → 404 `not_found`; missing/unexpected/bad arguments → 422 `validation_error`;


| Port | Status | Notes |
|---|---|---|
| `naqi_now(ward_id)` | live | CPCB NAQI; IDW of healthy reference stations ≤ 10 km, else CAMS (`origin` interpolated / modelled) |
| `readings_near(lat, lng, radius_km, hours)` | live | All stations in radius **incl. CAMS grid cells** (`origin` modelled) and simulated sensors (`is_simulated`) |
| `series(station_id, pollutant, hours)` | live | Hourly, oldest first; hour labelled by its start |
| `weather_at(lat, lng, at)` | live | Nearest 0.1° cell, nearest hour within 3 h (past or forecast) |
| `wind_history(lat, lng, hours)` | live | Hourly, oldest first |
| `fires_near(lat, lng, radius_km, hours)` | live | Empty until `FIRMS_MAP_KEY` is set |
| `features_near(lat, lng, radius_km, kinds)` | live | GeoJSON; industrial and construction features carry **no names** |
| `forecast(kind, id, pollutant)` | live | Trained LightGBM quantile model (`vayunetra-forecast@v1`); `+cams-fallback` (bias-corrected CAMS) when the station has < 36 h history |
| `episode(ward_id)` | live | P(NAQI > 200 in 24 h), start, peak, duration, GRAP stage from the NAQI forecast |
| `hotspots()` | live | Highest exposure priority first |
| `ward_series(ward_id, pollutant, hours)` | live | 1 km grid estimate at the ward centroid per hour; `station_id = "ward:<id>"` |
| `weather_normalised(ward_id, pollutant, hours)` | live | Random-forest deweathering, pm25/pm10; `horizon_h` ≤ 0 = hours before now, `observed` = raw value, p10–p90 over weather draws |
| `replay_clock()` | live | Virtual "now" during replay |

Events: subscribe to `GET /api/stream` and handle `pollution_event`. All ports read the virtual clock, so during a
replay they see the episode's hour.

## Decisions the spec leaves open

| Topic | Decision |
|---|---|
| `centroid: [number, number]` (Ward, Hotspot) | **`[lng, lat]`**, GeoJSON order, like every coordinate. Leaflet needs `[lat, lng]`: swap on the client. |
| SSE path | **`/api/stream`** (§8.1). §4.1 mentions `/api/events`; that name is not served. |
| SSE framing | `id: <n>` / `event: <name>` / `data: <json>`; `retry: 5000`; `: heartbeat` every 15 s. |
| SSE payloads | `pollution_event` = PollutionEvent · `naqi_updated` = `{ at, wards: { ward_id, naqi: Naqi }[] }` (same items as `/api/air/wards`; after every ingestion run and replay step) · `replay_tick` = ReplayState |
| Optional fields | Absent, never `null`. |
| Timestamps | ISO 8601 UTC with `Z`. Hourly values are labelled by the hour they **start**. |
| Errors | `ApiError`. Codes: `validation_error` 422, `not_found` 404, `outside_coverage` 404 (> 25 km from every ward), `replay_inactive` 409, `episode_not_built` 409, `no_data` 503 (ingestion not finished), `not_implemented` 501, `method_not_allowed`, `rate_limited`, `internal_error`. |
| `/api/health` | `{ ok, mode: "fixtures" \| "live", replay: ReplayState, versions: { api, contract, fixtures } }` |
| `/api/meta/features` | `kind` required. Properties `{ id, kind, name?, source }`; industrial/construction have no `name`. |
| `/api/air/grid` | 1 km points `{ value, provenance }` (461 cells inside GHMC), any pollutant; interval in `provenance.uncertainty`. |
| `/api/weather/wind-field` | leaflet-velocity `[U, V]`, 6 × 5 at 0.1°, rows north→south, columns west→east. |
| `/api/forecast` | `pm25`, `pm10`, `naqi` (others 404). Interim CAMS pass-through in P1; `drivers` arrive with A20. NAQI forecast uses the PM2.5/PM10 sub-indices only. |
| `/api/trust/metrics` | Real evaluation rows: `forecast_pm25`/`forecast_pm10` (MAE, RMSE, bias vs `persistence` and vs `cams`, `p10_p90_coverage`, per horizon), `anomaly` (precision, recall, real_events_per_station_day), `episode` (precision, recall, brier). |
| `/api/air/placement?k=` | **Additive (A22):** `[{ lat, lng, ward_id, ward_name, covered_population_est, reason }]` — suggested sites for new sensors. |
| `Ward.population` | Not served: the GHMC boundaries carry no population. Hotspots use a labelled equal-share estimate (`population_est`). |

## Ids (live mode)

- Wards: **`W` + GHMC ward number**, e.g. `W091` Khairatabad (144 wards from OSM). *Fixtures mode still uses the P0 demo ids `W-KKP-03` etc.*
- Stations: `openaq-<location id>` (reference / lowcost), `cams-<lat>_<lng>` (`kind: grid`, CAMS cells, modelled), `sim-01`…`sim-12` (`kind: simulated`; `sim-07` drifts, `sim-11` flatlines by design), `syn-con-1/2` (synthetic replay only).
- Events: `evt-<ward>-<yyyymmddhh>`; replay events `evt-replay-<ward>-<yyyymmddhh>`, `is_replay: true`.
- Hotspots: `hs-<yyyymmddhh>-<n>`, kept while the hotspot persists.

## Replay

| Episode | Window (UTC) | Data |
|---|---|---|
| `diwali_2025` | 2025-10-20 06:30 → 10-21 12:30 | 14 CPCB/TSPCB stations (real history) + ERA5 + CAMS. One `pollution_event` at the onset (18:30 IST) that escalates to `critical` |
| `bhogi_2025` | 2025-01-12 12:30 → 01-13 12:30 | Same sources. **Renamed from `bhogi_2026`**: January 2026 is not in the public CPCB archive yet |
| `construction_synthetic` | 2026-11-10 00:30 → 11-11 06:30 | Real ERA5 + CAMS, synthetic coarse-dust spike from two labelled sensors (`is_simulated: true`) |

Replay station ids: `cpcb-site_<n>` (reference; coordinates approximate), `cams-<cell>` (grid), `sim-NN`, `syn-con-N`.
Every replay row has `origin: replay`, `provider: replay:<episode>`, original source in `lineage`.
One event per episode: candidates within 40 km and 12 h of an open event extend it (station_ids, severity) instead of
opening a new one; only the first emission goes on `/api/stream`.

## Known limitations (state them in the UI)

- Without `OPENAQ_API_KEY` there are no ground stations: ward NAQI is CAMS-only (`origin: modelled`), and CAMS ozone
  over Hyderabad reads high (~130 µg/m³ max 8 h), so NAQI is O3-dominated "Moderate". Labelled "not bias-corrected".
- CAMS global is 0.4° (~45 km): neighbouring wards share values when no station is near.

## Database (0001_core.sql)

A's tables per §9.1, plus **`grid_values`** (gridded CAMS/IDW values). RLS on, no policies; the API uses the service
role. B references A rows by text id only. Write-through is built but not yet verified against Supabase.
