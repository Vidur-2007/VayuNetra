# Part C · contract notes (authority app)

What C assumes about A's and B's APIs beyond master §7–§9. C never changes the contract; mismatches found in hybrid mode are logged here (C9).

## Where C reads the other parts

- Part A's branch is **`feat/data-ai`**, not `feat/data` as the master spec says. C's fixture sync reads `origin/feat/data-ai`.
- Part B's branch is `feat/intel`.
- `apps/authority/scripts/sync-fixtures.mjs` copies A's `data/fixtures/*`, `data/geo/features/*` and `data/replay/episodes.json`, plus B's `services/intel/fixtures/api/*`, into `src/mocks/fixtures`. It also turns B's recorded investigation steps into JSON-lines streams. Re-run it with `npm run sync:fixtures` whenever A or B update their fixtures.

## Mismatches between A and B (for A and B to settle; C remaps in its mocks only)

| Topic | A | B | What C's mocks do |
|---|---|---|---|
| Ward ids | `W-<zone>-<nn>` (`W-KKP-01` Kukatpally, `W-SEC-04` Malkajgiri, `W-LBN-04` Uppal) | `kukatpally`, `malkajgiri`, `uppal`, `sanathnagar` | Remap B → A: `kukatpally→W-KKP-01`, `malkajgiri→W-SEC-04`, `uppal→W-LBN-04`, `sanathnagar→W-KKP-03` (the ward holding `st-sanathnagar`; A has no Sanathnagar ward) |
| Station ids | `st-sanathnagar`, `sim-01`, `sim-02`, … | `sanathnagar_tspcb`, `ls_kukatpally_01`, … | Remap `sanathnagar_tspcb→st-sanathnagar` only. B's `ls_*` ids stay as they are, because A has no matching simulated stations |

In hybrid mode C shows whatever ids the servers return. Ward names come from A's `/api/meta/wards`, so B's short ids display as raw ids until the two parts align.

## Conventions C relies on (from A's and B's notes)

- `centroid` is `[lng, lat]` (GeoJSON order). C swaps it for Leaflet with `toLatLng`.
- SSE paths:
  - A: `/api/stream`, named events `pollution_event`, `naqi_updated` and `replay_tick`.
  - B: `/api/intel/stream`, named events `incident_opened`, `incident_updated` and `alert_created`.
  - B: `/api/investigations/{id}/stream`, unnamed `AgentStep` messages that resume with `?after=<seq>` or `Last-Event-ID`.
- Optional fields are omitted, never `null`.
- `Hypothesis.contribution_low/high` are percentages (0–100). `Action.effect_low/high` are fractions (0–1) of the targeted share. Scenario reductions are in µg/m³.
- `POST /api/alerts` needs the header `X-VayuNetra-Role: authority`. C's client sends it.
- `GET /api/forecast` models `pm25`, `pm10` and `naqi`; other pollutants return 404 with `detail.available`.

## C-specific choices

- In mock mode the Diwali incident (`inc_diwali_kkp`) is **not** open at cold start. The mock data stream fires `pollution_event` 7 s after the shell mounts, then `incident_opened`. The recorded run then replays its 36 steps at realistic pace up to `awaiting_approval`. Opening `/incident/inc_diwali_kkp` directly also opens it.
- Mock `approve` replays B's recorded reporter steps, then marks the incident `action_assigned` and emits an `alert_created`.
- Hybrid fallback covers network errors, timeouts (12 s for GET, 25 s for POST), 404 and 501, and an SSE stream that never opens. Each fallback is counted in the "Mock data" badge.

## Mock-only synthesis (C4)

These exist only in C's mocks so the demo ward stays consistent; A's and B's servers replace them in hybrid mode.

- `GET /forecast?pollutant=naqi&id=W-KKP-01` converts B's Diwali PM2.5 forecast with the CPCB PM2.5 sub-index. In the real system A's engine computes NAQI.
- In replay, forecast hours the replay clock has passed get an `observed` value near p50, so the chart shows the observed line growing during the demo.
- The mock replay clock starts at `2025-10-20T16:30:00Z` (22:00 IST), the Diwali detection time.

## Ages during replay

When a replay is active, any timestamp within 7 days of the replay clock (or with `origin: 'replay'`) is aged against the replay clock. Everything else is aged against wall time (`src/lib/clock.ts`).

## Phase 2 (C5–C7): what C uses, and what C asks B for

Uses B as documented: `simulate` with `reductions` as fractions 0–1 per source (C's sliders), `optimise` (whose portfolio is stored on the investigation, so it can be approved), `approve {portfolio_id, note}`.

**Requests to B (additive) — all four live on `feat/intel` 6cd93fd (2026-11-29). C calls them with no mock fallback in hybrid mode; C's mocks mirror them for mock mode only:**
1. `GET /api/incidents/{id}/assignments` → `Assignment[]`. Incident Command lists assignments with deadlines; today the only way to get them is `POST …/assign`, which replaces them.
2. `GET /api/reports?incident_id=` → `CitizenReport[]` for the reports linked to an incident. `?ids=` needs ids C does not have.
3. `POST /api/incidents/{id}/reopen` → `Incident`. The spec asks Incident Command for close/reopen; B has close only.
4. `optimise` accepts `actions_override: [{id, effect_low?, effect_high?, cost_inr?}]` for that request only; the portfolio id ends in `_edited`. The Studio sends the person's edits and labels such portfolios "uses your edited assumptions".
   Reopen returns the furthest stage reached (`verifying` › `action_assigned` › `awaiting_approval` › `detected`); C's mock does the same.

**Mock-only:** C's mock `simulate`/`optimise` compute from the hypotheses' contribution ranges and the catalogue (greedy). B computes the real scenarios. Closing an incident in mock mode creates a verification from the Bhogi template, retargeted and labelled mock.

## C9 · hybrid mode against laptop 1 (log)

Config: `apps/authority/.env.local` (git-ignored) with `VITE_API_MODE=hybrid`, `VITE_DATA_API=http://192.168.1.17:8000/api` and `VITE_INTEL_API=http://192.168.1.17:8001/api`.

| When | Finding | Fix / owner |
|---|---|---|
| 2026-11-29 | Laptop 2 (192.168.29.122, gateway 192.168.29.1) cannot reach 192.168.1.17: ping and HTTP time out. The laptops are on different subnets, so not the same network. | Network setup, not code. Plan: Cloudflare quick tunnels on laptop 1 for :8000 and :8001 (addresses kept out of git). |
| 2026-11-29 | B in `PORTS_MODE=http` uses A's live ward ids (`W` + GHMC number, e.g. `W059`). Only B's fixture incidents keep the short ids (`kukatpally`). | C needs no remap: ward names come from A's `/api/meta/wards`. A short fixture id shows as the raw id. |
| 2026-11-29 | B now serves live verification, LP optimiser with `greedy_comparison` (defaults ₹1.5 lakh and ₹4 lakh), verifier `rejected[]`, and approval returning the finished Investigation with its report. | C: hybrid no longer falls back to mocks on B's 404/501 (a 404 `no_verification` is a real answer); only an unreachable server or a timeout falls back. Rejected hypotheses are shown as "not enough independent evidence". The report shows on `report_ready` or a finished investigation. Studio budgets now default to ₹1.5 / ₹4 lakh. |
| 2026-11-29 | A has no Diwali replay yet. Live incidents come from A's `construction_synthetic` replay (ward `W059`). | The demo path runs on whichever incident B opens. The Diwali flow needs B in stub mode, or A's Diwali replay. |

## C10–C11 (stretch)

- Plume cone uses `GET /weather/now?lat=&lng=` at the incident: `wind_dir_deg` is the direction the wind comes **from**, so the cone points to +180°. It is display geometry, not dispersion.
- Replay controls call `POST /replay/start {episode_id}`, `/replay/step {hours: 1}` and `/replay/stop`, and expect `replay_tick` on `/stream` after each. Episodes are listed in the app (`diwali_2025`, `bhogi_2025`, `construction_synthetic`), because A has no list endpoint. **Request to A (optional):** `GET /api/replay/episodes`.
- On each `replay_tick`, C refetches `/hotspots` and `/air/*`. Snapshots of `/hotspots` per replay hour give the movement slider.
- **Request to A:** fill `Ward.population` (optional in §7.3) in `/meta/wards` for the exposure overlay. Without it the layer says "No data".
- **Mock-only:** wards get a stable made-up population, hotspots drift north-east with the replay clock, and the replay no longer ticks by itself. It moves only through the controls, as with A.

### C9 run against A's and B's real code (2026-11-29)

Laptop 1 was still unreachable, so A and B were run on laptop 2 from merged `main` (A and B PRs #1 and #2), in a scratch worktree outside this branch:
- A: `DATA_MODE=fixtures`, port 8010 (8000 was taken locally).
- B: `PORTS_MODE=http` against that A, then `PORTS_MODE=stub`.
- The app ran with `VITE_API_MODE=hybrid` against both. Script: `apps/authority/scripts/hybrid-demo.mjs`.

**Result: the full authority demo path passes with zero mock fallbacks.**
- City Map loads from A.
- `inject-event` opens an incident: toast and pulse.
- Command Center streams 43 live steps to awaiting approval; leading hypothesis "Other sources" at 70–90 %; B's rejected hypothesis shown (Traffic).
- Optimiser returns B's LP portfolio.
- Approve returns the finished run with the report and a B-written Telugu alert.
- Incident Command shows 4 assignments; close shows B's live verification ("No clear change yet", −1.6 µg/m³, CI −8.4 to 4.4, with B's four warnings).
- Bhogi shows a verified improvement of −26.7 µg/m³.
- Trust Centre shows B's real metrics (attribution top-1 84 % vs majority class 18 %).
- Forecast loads from A.

All 19 A endpoints and every B endpoint C uses return contract shapes with CORS for `localhost:5174`.

| Finding | Owner | Note |
|---|---|---|
| With no LLM keys, `POST /alerts` returns the **English** text in `message.hi` and `message.te`. The app shows it under the Hindi and Telugu labels. | **B** | Suggest leaving the field empty, or flagging it (e.g. `translated: false`), when no translation was made, so C can show "translation unavailable". The report alerts from the approval did come back translated (templates). |
| B's fixture and injected incidents use short ward ids (`kukatpally`) that A's `/meta/wards` does not know, so C shows the raw id. | **B** (fixtures) | Already known; B notes the remap can't match both A id sets. Live A events carry A's ids, so this only affects B's fixtures. |
| In `PORTS_MODE=http` with A in `DATA_MODE=fixtures`, `POST /api/ports/weather_at` returns 404, so B's run fails at `get_weather` (`run_failed: PortError`). C shows the failed run correctly. | **A/B** (FYI) | Fine on laptop 1, where A is live. If fixtures mode should support B's http mode, A could serve the ports from fixtures, or B could fall back per port. |
| Local setup only: lightgbm and xgboost on macOS need `libomp` (`brew install libomp`). | setup | Ran with the libomp bundled in scikit-learn's wheel via `DYLD_FALLBACK_LIBRARY_PATH`. |

Still not done: the same run against **laptop 1's live data** over the network. The two laptops are on different subnets, and the tunnel URLs have not arrived.

## Main theme (branch feat/citizen-landing-redesign)

- Authority app re-themed to the VayuNetra main theme (same as the citizen landing): `data-theme="paper"` by default with paper `#f3efe7`, ink `#1e1d1a`, neem accent `#2f6b4f`; `ink` is now the theme's warm night palette. Fraunces headings (h1/h2), Manrope text and tabular numbers; softer radii (10/18 px) and pill buttons.
- Change is token-level (`design/tokens.css`, `design/fonts.css`); components keep their Tailwind token classes. Map overlay colours that Leaflet writes into SVG/canvas now resolve from the tokens at runtime (`lib/theme.ts`), and the paper basemap is a warm, desaturated OSM so AQI colour stays the loudest thing.
