# Part A · contract notes

What Parts B, C and D need to know about the Data API beyond master §7–§9. Additive changes only.
Part A's branch is **`feat/data-ai`** (the master spec's `feat/data`). Read from another branch with:
`git fetch && git show origin/feat/data-ai:docs/contract-notes/A.md`

## Running A's dev server (laptop 1)

```bash
cd services/api
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt   # once (Windows path; use .venv/bin on macOS/Linux)
.venv/Scripts/python -m uvicorn vayunetra_api.main:app --port 8000
```
OpenAPI docs: http://127.0.0.1:8000/docs. Use `127.0.0.1`, not `localhost`, on Windows (localhost adds ~200 ms per request).
CORS allows `http://localhost:5173`, `:5174` and their `127.0.0.1` forms.

## Current mode: fixtures (P0)

`/api/health` → `mode: "fixtures"`. Every endpoint returns contract-exact data from `data/fixtures/*.json`.
Fixture values are plausible for Hyderabad but **not measurements**: every provenance carries `lineage: ["fixture:<file>"]`.
The fixture "now" is `2026-11-28T06:30:00Z`; `since_h` / `hours` filters are relative to it.

## Decisions the spec leaves open

| Topic | Decision |
|---|---|
| `centroid: [number, number]` (Ward, Hotspot) | **`[lng, lat]`**, GeoJSON order, same as every polygon/point coordinate. Leaflet needs `[lat, lng]`: swap on the client. |
| SSE path | **`/api/stream`** (§8.1 table). §4.1 mentions `/api/events`; that name is not served. |
| SSE framing | `id: <n>` / `event: <name>` / `data: <json>`; `retry: 5000`; `: heartbeat` comment every 15 s. Events: `pollution_event` (PollutionEvent), `naqi_updated`, `replay_tick` (ReplayState). |
| Optional fields | Absent, never `null`. |
| Timestamps | ISO 8601 UTC with `Z`, second precision. |
| Errors | `ApiError`. Codes: `validation_error` (422), `not_found` (404), `outside_coverage` (404, place > 25 km from every ward), `replay_inactive` (409, step without start), `method_not_allowed`, `rate_limited`, `not_implemented` (501), `internal_error`. |
| `/api/health` | `{ ok, mode: "fixtures" \| "live", replay: ReplayState, versions: { api, contract, fixtures } }` |
| `/api/meta/features` | `kind` is required. Feature properties: `{ id, kind, name?, source }`. |
| `/api/air/grid` | Point features `{ value, provenance }`. Fixtures cover `pm25` and `pm10`; other pollutants return an empty FeatureCollection. |
| `/api/weather/wind-field` | leaflet-velocity array `[U, V]`; headers `parameterCategory 2`, `parameterNumber 2` (U) / `3` (V), `nx, ny, lo1, la1, lo2, la2, dx, dy, refTime`. Rows north→south, west→east. |
| `/api/forecast` | Pollutants with a model: `pm25`, `pm10`, `naqi`; others → 404 with `detail.available`. `drivers` only when `explain=true`. In fixtures mode the template is retargeted to the requested `kind`/`id`. |
| `/api/air/series` | `hours` 1–720 (default 24); oldest first. Fixtures: `pm25`, `pm10` for every station, 48 h. |
| Replay | Episodes: `diwali_2025`, `bhogi_2026`, `construction_synthetic` (see `data/replay/episodes.json`). `step` clamps at the episode end; `stop` returns `{ active: false }`. |

## Fixture ids (stable until A1 replaces wards with GHMC boundaries)

- Wards: 30 demo wards `W-<zone>-<nn>` (e.g. `W-KKP-03` Moosapet, `W-CHR-01` Charminar), Voronoi cells of locality centroids, labelled approximate.
- Stations: 11 reference `st-*` (e.g. `st-sanathnagar`, `st-zoo-park`) + simulated `sim-01`, `sim-02` (flatline).
- Event `evt-fx-0001`: PM2.5 spike 182 µg/m³ at `st-sanathnagar`, ward `W-KKP-03`, 2 h before fixture now.

## Port functions (§9.2) — status for Part B

None live yet: every function in `vayunetra_api/engines/ports_impl.py` raises `NotImplementedError`. Keep `PORTS_MODE=stub`.
For `PORTS_MODE=http`, the §8.1 endpoints already return contract-shaped data. A10 will list each port as it goes live.

## Database (0001_core.sql)

A's tables per §9.1, plus one addition: **`grid_values`** (gridded CAMS/IDW values per cell, variable and hour), which A2 needs.
All A tables have RLS on with no policies; the API uses the service role. B references A rows by text id only.
