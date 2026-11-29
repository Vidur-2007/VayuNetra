# Contract notes — Part B (Intelligence API, `services/intel`)

For C and D (frontends) and A (ports). Contract changes are additive only and logged here.

## Running B

- Dev server: `cd services/intel && uvicorn vayunetra_intel.dev_app:app --port 8001`, so `VITE_INTEL_API=http://localhost:8001/api`
- CORS allows `http://localhost:5173`, `:5174` and their `127.0.0.1` forms.
- `PORTS_MODE=stub` (default) needs nothing from A. `PORTS_MODE=http` reads A on `DATA_API_URL` (default `http://127.0.0.1:8000/api`). In http mode B also follows A's `/api/stream` and opens one incident per `pollution_event` (dedupe: same event id ignored; same ward + pollutant within 3 h updates the open incident).
- Dev-only `GET /api/health` on :8001 reports `ports_mode` and LLM provider status. After integration, A's `/api/health` replaces it.

## Stub data (what the frontends see now)

All stub data is replay or fixture data. `is_replay=true`, and provenance carries `origin='replay'` or `'simulated'` with provider `fixture:<episode>`.

| Id | What |
|---|---|
| `inc_diwali_kkp` / `inv_diwali_kkp` | Diwali 2025 night PM2.5 spike, ward `kukatpally`, **awaiting_approval**, portfolios `pf_diwali_300k`, `pf_diwali_600k` |
| `inc_bhogi_mkg` / `inv_bhogi_mkg` | Bhogi 2026 morning, ward `malkajgiri`, **closed**, with report + verification (control ward `uppal`) |
| `inc_fault_snt` / `inv_fault_snt` | Flatlined simulated sensor, ward `sanathnagar`, **dismissed** |

Ward ids used: `kukatpally`, `sanathnagar`, `malkajgiri`, `uppal`. Station ids: `ls_kukatpally_01`, `ls_kukatpally_02`, `sanathnagar_tspcb`, `ls_sanathnagar_03`. **A:** if your ward or station ids differ, tell me and I'll align the fixtures. In http mode ids come from you anyway.

`POST /api/intel/dev/inject-event` with no body injects the Diwali event stamped *now*. That opens a new incident, and its run streams 36 agent steps about 0.35 s apart (`STUB_STEP_DELAY_S`) until `awaiting_approval`.

## Conventions

- **Optional fields are omitted, never `null`** (TS `field?:`).
- **Units:** `Hypothesis.contribution_low/high` are percent (0–100). `Action.effect_low/high` are fractions (0–1) of the targeted sources' contribution removed. `ScenarioResult.immediate`, `per_action[]` and `Portfolio.greedy_comparison.reduction_mid` are PM2.5 reductions in µg/m³. `naqi_after` is an NAQI range.
- **Verification `before`/`after` as `ForecastPoint[]`:** `observed` is the treated ward's value, and `p10/p50/p90` are the counterfactual band from the control ward. `horizon_h` is 0.
- **Errors:** `{"error": {"code", "message", "detail?"}}`. Codes used so far: `not_found`, `validation_error`, `not_awaiting_approval`, `incident_not_open`, `already_closed`, `already_dismissed`, `infeasible`, `no_verification`, `consent_required`, `photo_too_large`, `forbidden`.

## Status transitions (stub; the LangGraph run follows the same ones)

`detected → investigating → awaiting_approval →` **approve** `{portfolio_id, note}` `→ action_assigned` → **close** `→ closed`. **dismiss** works from any open status.
- Approve creates the report, the assignments for the approved portfolio and a citizen `incident` alert, then returns the `Investigation` (`status: finished`).
- **assign** `{portfolio_id}` replaces the incident's assignments with that portfolio's.
- `verifying` is set by the verification engine (B14) once post-action data exist.

## Server-sent events

| Stream | Format |
|---|---|
| `GET /api/investigations/{id}/stream` | Unnamed messages (`onmessage`): `id: <seq>` + `data: <AgentStep>`. Resumes from `Last-Event-ID` or `?after=<seq>`. `?follow=false` closes once the run is no longer `running` (tests); by default it stays open |
| `GET /api/intel/stream` | **Named** events (`addEventListener`): `incident_opened` and `incident_updated` (data = `Incident`), `alert_created` (data = `Alert`) |
| `POST /api/assistant/ask` | Unnamed: `data: {"delta": "…"}` repeated, then `data: {"done": true, "citations": [...], "tools_used": [...]}`. It's a POST, so read it with `fetch` + a stream reader, not `EventSource` |

Heartbeat on every stream: an SSE comment `: heartbeat` every 15 s (and one on connect).

## Approval and report (B11)

`POST /api/incidents/{id}/approve {portfolio_id, note}` resumes the paused run and returns the finished `Investigation`:
- `report.markdown` has the sections Situation, Probable sources, Approved actions, Expected outcome, Public advisory and Basis. Citations appear as `[R1]`… and match `report.citations[]` (title + URL).
- `report.alerts` has en/hi/te. The format is `"<ward>: air quality <band> (NAQI <n>). Probable source: <source>. <advice>"`, and hi/te always keep "NAQI" and the digits.
- The `report_ready` step output says whether the plan and each translation came from the LLM or the template.
- Assignments (`asg_<incident>_<n>`) are created for the approved portfolio, the incident becomes `action_assigned`, and an `alert_created` event fires on `/api/intel/stream`.

## Verification (B14)

`GET /api/verification/{incident_id}` is computed live once actions are assigned. Before that it returns 404 `no_verification`. The first call moves the incident from `action_assigned` to `verifying`.
- `effect` is in µg/m³ PM2.5; negative means improvement. `ci_low`/`ci_high` are the 95 % bootstrap interval.
- `before`/`after` are hourly points: `observed` is the treated ward, and `p10/p50/p90` is the counterfactual built from the control ward. `horizon_h` is hours relative to when the actions took effect (negative before).
- Always show `warnings`. They state when the result is weak (no control, short post period, replay data, interval includes zero).

## Verifier (B10)

The `verifier_decision` step output is `{ok, sufficient, problems[], rejected[{source, rank, kinds, reason}], kept[], text_problems, loop, action}`. `action` is one of `loop`, `accept`, `accept_after_rejections`, `accept_with_fallback`, `no_hypothesis_met_the_evidence_bar`. Rejected hypotheses are removed from `Investigation.hypotheses`, which are re-ranked from 1. Show `rejected` in the Command Center as "not enough independent evidence".

## Mitigation (B7/B8)

- `GET /api/mitigation/actions` serves the 14-action catalogue (`data/actions/actions.json`). Every number is an assumption, and each action has a `note` on its basis.
- `POST /api/mitigation/simulate` takes `{incident_id, reductions}`, where `reductions` maps source category → **fraction 0–1** removed. Values outside 0–1 return 422. **Additive:** `action_ids: string[]` simulates catalogue actions instead, with lead times and active hours, and fills `per_action`. With `reductions` only, `per_action` is `[]`.
- Ranges: `immediate.low ≤ immediate.high ≤ baseline_pm25`, and `forecast_impact[]` keeps `p10 ≤ p50 ≤ p90`. `naqi_after` is the CPCB PM2.5 sub-index of the reduced concentration, max'd with the other pollutants' current sub-indices.
- `POST /api/mitigation/optimise` builds a portfolio from the incident's investigation and stores it on that investigation, so it can be approved or assigned. It is a PuLP/CBC mixed-integer program (`method: "lp"`), always with `greedy_comparison`. If the solver fails it falls back to `method: "greedy"`. Constraints: budget, `max_lead_time_h`, department capacity, exclusivity. `protected_exposure` also values advisories and sensitive sites within 1 km; those portfolio ids end in `_px`.

## Requests from Part C (2026-11-29): all four done

1. `GET /api/incidents/{id}/assignments` → `Assignment[]`, sorted by deadline. Returns `[]` before assignment.
2. `GET /api/reports?incident_id=<id>` → `CitizenReport[]` linked to the incident, including duplicates (these carry `duplicate_of`). `?ids=` still works.
3. `POST /api/incidents/{id}/reopen` → `Incident`. Only for `closed` or `dismissed` incidents, otherwise `409 not_closed`. The incident returns to the furthest stage its work reached: `verifying` (it has a verification), `action_assigned` (it has assignments), `awaiting_approval`, or `detected`.
4. `POST /api/mitigation/optimise` accepts `actions_override: [{id, effect_low?, effect_high?, cost_inr?}]`.
   - The edits apply to that request only; the catalogue is unchanged.
   - The portfolio id ends in `_edited`, and `scenario.assumptions` lists the edited actions.
   - An unknown id, or `effect_low > effect_high`, returns 422.

Ward and station ids: in `PORTS_MODE=http` B uses A's ids, from A's events and ports. Only B's fixture incidents (`inc_diwali_kkp`, `inc_bhogi_mkg`, `inc_fault_snt`) keep B's short ward ids. In live mode A's ids are `W` + GHMC number, which differs from A's own fixture ids, so a fixed remap can't match both.

## Additive details

- `POST /api/alerts` needs the header **`X-VayuNetra-Role: authority`** (demo role, no real auth); otherwise `403 forbidden`. B translates `message_en` into hi/te.
- **Assistant (B16):** the final SSE message is `{done: true, citations: [{id, kind: "tool"|"evidence"|"regulation", title, url?}], tools_used: string[], ward_id, answer_source: "llm"|"deterministic"}`. The answer text cites tool and evidence ids in square brackets, e.g. `[get_naqi] [ev_sig_ratio]`, and those ids match `citations[].id`.
- `POST /api/reports` is multipart: `kind`, `lat`, `lng`, `lang`, `consent` (must be `true`, otherwise `422 consent_required`), optional `text` and `photo` (≤ 8 MB; anything that isn't an image returns `422 bad_image`).
  - `status` is `linked` (with `incident_id`) when an open incident is within 2 km, `duplicate` (with `duplicate_of`) when another report is within 300 m and 2 h, `checked` when only the photo was labelled, otherwise `received`.
  - `photo_url` is EXIF-free. It's either a Supabase public URL or `/api/reports/{id}/photo` (additive).
  - `text` is stored with phone numbers and emails masked.
- **Web push (B13):** `GET /api/push/vapid-public-key` → `{public_key}` (additive) is the `applicationServerKey`. `POST /api/push/subscribe` takes the browser `PushSubscription` JSON plus optional `ward_id` and `lang` (`en`/`hi`/`te`). `keys.p256dh` and `keys.auth` are required. The decrypted push payload is `{title, body, lang, alert_id, ward_id, severity, url}`, with `body` in the subscriber's language. In the service worker, show `title` and `body`, and open `url` on click.
- Table `reports` (approved plans + daily briefs) is in `1001_intel.sql` alongside the §9.1 list.

## Ports: what B needs from A (master §9.2)

B's `http` adapter calls A's additive `POST /api/ports/{name}` for every function `GET /api/ports` lists as live. That has been verified against A's dev server. For anything else it falls back to composing §8.1 endpoints, as follows:

| Port | A endpoint used |
|---|---|
| `naqi_now` | `/air/now?ward_id=` → `.naqi` |
| `readings_near` | `/air/stations` filtered by distance, then `/air/series` per pollutant |
| `series` | `/air/series` |
| `weather_at` | `/weather/now` (A's virtual clock makes "now" the replay time) |
| `fires_near` | `/fires?since_h=`, filtered by distance |
| `features_near` | `/meta/features?kind=`, filtered by distance |
| `forecast` / `episode` / `hotspots` | `/forecast`, `/episodes` (filtered by ward), `/hotspots` |
| `ward_series` | stations in the ward, then `/air/series` |
| `replay_clock` | `/replay/state` `.clock` (falls back to now when replay is inactive) |

**Requests to A (additive):**
1. `GET /api/weather/history?lat=&lng=&hours=` → `Weather[]` hourly, for `wind_history` and the back-trajectory. Until it exists, B uses the current weather only.
2. `GET /api/trend/weather-normalised?ward_id=&pollutant=&hours=` → `ForecastPoint[]` (A16), for `weather_normalised`.

At integration, `PORTS_MODE=inproc` calls `vayunetra_api.engines.ports_impl.<fn>` directly. Results may be dicts or Pydantic models, and B validates them against its own §7 models.

## Integration hooks (laptop 3 §I2)

- `from vayunetra_intel import router, on_pollution_event`
- `app.include_router(router)`: every route is under `/api`.
- `on_pollution_event(event)` accepts a `PollutionEvent` dict or model.
