# Progress — Part B (AI Intelligence)

Branch `feat/intel` · Folder `services/intel/` · Dev server `uvicorn vayunetra_intel.dev_app:app --port 8001`
Status key (master §14): **Working** / **Partial** / **Mocked** / **Not built**, checked in the running app.

Last updated: 2026-11-29 · **final (B-P3)**

## B-P0 · Own scaffold

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| B0.1 | Package `vayunetra_intel`: config, db, schemas, `api.router`, `dev_app`, requirements, `.env.example` | R | Working | `schemas.py` = master §7 with `extra='forbid'`; unset optionals omitted from JSON |
| B0.2 | `ports.py` with §9.2 signatures; `stub` / `http` / `inproc` adapters; `PORTS_MODE` | R | Working | stub = own fixtures; http prefers A's `POST /api/ports/{name}` (verified live against A's dev server), §8.1 composition as fallback; inproc raises a clear error until integration (tested with a fake A module) |
| B0.3 | `supabase/migrations/1001_intel.sql` | R | Partial | Parses with the Postgres grammar (pglast); **not yet applied** to the team Supabase project (no credentials on this clone yet) |
| B0.4 | LLM gateway (Gemini + Groq), prompt files, cache, call log, `DEMO_MODE`, PII masking | R | Working | Tested with providers mocked at `httpx.post` (retry, fallback, repair, cache, DEMO_MODE replay, PII masking, rejected-text eviction). **No live Gemini/Groq key has been used** |
| B0.5 | Every §8.2 endpoint stubbed from fixtures; `tests/test_contract.py` | R | Working | Every endpoint now real (fixtures only seed history). Final sweep: 23/23 §8.2 endpoints contract-valid on the running dev server; `tests/test_contract.py` asserts the router = §8.2 + 4 logged additive routes |

## B-P1 · Investigation loop

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| B1 | Tools `tools/*.py` via ports | R | Working | All 14 tools in `tools/` registry, tested with stub ports (`tests/test_tools.py`). Traffic is simulated and labelled; `search_regulations` uses the RAG index (B12). Readings stats come from stations that rose, then measuring stations, CAMS cells last |
| B2 | Evidence fusion `engines/evidence.py` | R | Working | 14 deterministic signals (incl. separate SO2 / industry-upwind, neighbour-rise / far-trajectory, cooking hours, off-peak, added after B18) → Evidence with supports/contradicts, strength and lineage; softmax evidence scores; missing-evidence lists. One test scenario per category + determinism (`tests/test_evidence.py`) |
| B3 | Attribution `engines/attribution.py` (XGBoost on synthetic events) | R | Working | 3 000 synthetic events (`data/synthetic_events/make_events.py`, 6 % label noise, missing values). XGBoost + temperature calibration; **synthetic test split: top-1 0.84, top-3 0.93** (majority baseline 0.18). Blend α=0.5 with evidence scores; ranges widen with weaker strength; TreeSHAP top features; metrics in `intel_metrics` and `/api/intel/metrics`. Not field-validated |
| B4 | LangGraph graph `agents/graph.py` | R | Working | Master §6.1 topology: supervisor → data_agent → sensor_validation (fault → dismissed) → `Send` ×3 parallel (weather_transport, source_attribution, forecast_agent) → join → mitigation_agent → verifier (loop ≤ 2, widens search) → `interrupt` at human_approval → reporter. Pydantic `InvestigationState`; InMemorySaver locally, PostgresSaver with a Postgres `DATABASE_URL` (not yet exercised against Supabase). Steps persisted to `agent_steps` and streamed. mitigation_agent returns no portfolios until B8 |
| B5 | Event intake `on_pollution_event` (dedupe, start run; stub + http subscriber) | R | Working | inject-event (stub) and `StreamSubscriber` on A's `/api/stream` (http; reconnect + Last-Event-ID), tested against A's exact SSE framing. Dedupe by event id and ward + pollutant ≤ 3 h, only into incidents opened by events (B-P3 fix: a live Diwali event no longer merges into the fixture incident). **Verified live (2026-11-29)** against A's dev server: A's `construction_synthetic` replay emitted `evt-replay-W059-2026111004`, B opened one incident and the graph ran over A's real ports to `awaiting_approval` |
| B6 | Incident + investigation APIs, SSE with heartbeat, `/api/intel/stream` | R | Working | Live runs followed over SSE (steps appear as they happen; heartbeat 15 s; Last-Event-ID resume); `incident_opened` / `incident_updated` / `alert_created` on `/api/intel/stream`. Write-through persistence of incidents, investigations, evidence, hypotheses, portfolios, reports, agent_steps (same columns as `1001_intel.sql`), reloaded on startup; paused runs resume from a persistent checkpoint. Verified on SQLite only |
| B7 | Action catalogue `data/actions/actions.json` (14 actions) | R | Working | 14 spec actions with effect ranges (fraction of targeted contribution), ₹ cost, lead time, Hyderabad department; every one `is_assumption` with a basis note. Planning extras (active hours, exclusivity, department capacity) kept outside the contract. Served by `/api/mitigation/actions` |
| B8 | Scenario engine `engines/mitigation.py`, `/api/mitigation/simulate` | R | Working | Interval arithmetic (contribution range × combined effect range × baseline PM2.5, capped at 100 %); forecast p10/p50/p90 scaled over each action's lead time and active hours; NAQI-after via CPCB PM2.5 band helper. mitigation_agent proposes ₹1.5 lakh / ₹4 lakh portfolios (LP since B9; lead time, exclusivity, department capacity respected). Approving a graph run resumes it → report + assignments + citizen alert. Tests check exactness, ordering, monotonicity and lead-time shape |

**B-P1 exit check (2026-11-29, stub mode, live dev server):** an injected event opened one incident; the LangGraph run streamed 42 AgentSteps over ~16 s and stopped at `awaiting_approval` with 3 ranked hypotheses (leading: festival-fireworks smoke, 70–90 %, high), evidence for/against resolving to evidence ids, and missing evidence per hypothesis; `/api/mitigation/simulate` returned consistent ranges (baseline 224 µg/m³ → reduction 47.0–73.9 µg/m³, NAQI after 323–344); `/api/intel/stream` announced `incident_opened` and `incident_updated`. **http-mode half (2026-11-29):** with `PORTS_MODE=http` against A's live dev server, an event from A's `/api/stream` (construction_synthetic replay, ward W059) opened one incident and the run streamed 42 steps to `awaiting_approval` with ranked hypotheses, evidence for/against and missing evidence, using A's ports through `POST /api/ports/{name}`. Diwali/Bhogi replays are not built on A's side yet.

## B-P2 · Decisions

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| B9 | Optimiser `engines/optimiser.py` (PuLP) + greedy comparison | R | Working | CBC MILP: binary actions, per-source caps (no double counting), budget, lead time, department capacity, exclusivity; `reduction` or `protected_exposure` (advisories × sensitive sites). Chosen set re-scored with the exact interval engine; greedy comparison always attached. Tests: optimal vs brute force over all 2¹⁴ subsets; ₹3 lakh vs ₹6 lakh give different feasible portfolios |
| B10 | Verifier rules (≥ 2 evidence kinds, numbers in evidence, wording check, loop) | R | Working | Hypotheses with < 2 independent evidence kinds are rejected (listed in the decision) and the rest re-ranked; every number in text must be in evidence or that hypothesis's engine output; wording checked deterministically + LLM `verifier_wording` when available. Loops (wider search, ≤ 2) only when insufficient: leading rejected, nothing left, or a text problem. Portfolios re-planned on verified hypotheses. On Diwali, traffic (ratio/CO/NO2 = one kind) is rejected |
| B11 | Approval → resume → assignments → reporter; en/hi/te alerts | R | Working | Approve resumes the paused graph; reporter creates assignments (dept + deadline), a markdown plan citing regulation excerpts as [R1]… with title + URL (LLM plan accepted only if all its numbers are in its facts and its [Rn] exist), and an alert composed from engine values, LLM-translated to hi/te and glossary-checked (numbers, NAQI, band term, script) with fixed-template fallback. Citizen alert published; assignments persisted |
| B12 | RAG over CPCB/WHO/CAQM/NCAP documents | R | Partial | `rag/`: section chunks ≤ 800 tokens, 768-d vectors, hybrid cosine + BM25, pgvector `doc_chunks` writer; every hit cites title + URL; **15/15 test questions cite the right document**. Partial because: (1) the official PDFs could not be downloaded from this network (cpcb.nic.in times out, WHO IRIS serves a bot check), so the corpus is 5 curated summaries labelled as such (`data/regulations/corpus/`); `scripts/fetch_regulations.py` adds the PDFs' text when reachable; (2) no Gemini key here, so the committed index uses the offline `hash-768` embedder (rebuild with a key for Gemini embeddings); (3) pgvector path not run against Supabase |
| B13 | Alerts + Web Push (VAPID) | R | Working | pywebpush with VAPID (env keys, or a dev keypair generated into `.local/`); subscriptions persisted with ward + language; approval and authority alerts push to the ward's subscribers in their language; 404/410 removes expired ones. Test encrypts for a test browser keypair and decrypts the Telugu payload. **Not yet tried on a physical phone** (needs D's service worker) |
| B14 | Verification engine (DiD + bootstrap CI) | R | Working | DiD vs the best pre-period-correlated control ward (neighbours < 3 km excluded in http mode), 95 % moving-block bootstrap CI, raw before/after vs counterfactual band, weather-normalised check via A's port (A16 not built yet → warning), warnings for no/weak control, < 24 h post data, replay/simulated inputs, CI incl. 0. Bhogi fixture: −26.7 µg/m³ [−36.2, −18.4] vs Uppal. Approved incidents move to `verifying` |
| B15 | Daily brief `/api/brief/today` | R | Working | Built from live state (open incidents + leading hypotheses, worst ward NAQI, hotspots, episode risk, actions under way, latest verification), cites regulations as [S1]…; LLM text accepted only if all numbers are in the facts; en/hi/te alert for the worst ward |
| B16 | Assistant `/api/assistant/ask` (SSE, tools, en/hi/te) | R | Working | Resolves the ward (en/hi/te names), LLM picks tools from a validated registry (keyword routing fallback), engines/tools give every number, answer in the asked language (LLM text replaced if it adds a number or breaks wording rules), citations = tools + evidence ids + regulation title/URL. "Why did the air get worse in Kukatpally?" answered in en/hi/te with citations |
| B17 | Citizen reports (storage, EXIF strip, consent, vision, duplicates, link) | R | Working | Consent required; photos validated and re-encoded from pixels (EXIF + GPS removed, ≤ 1600 px); Supabase Storage when configured (mock-tested; not run against the real bucket), else local + `/api/reports/{id}/photo`; Gemini vision label (fallback "unclear"); duplicates ≤ 300 m / 2 h; linked to the open incident ≤ 2 km and fed to the investigation as citizen evidence; text PII-masked; persisted |
| B18 | Agent evaluation (20 scenarios) → `/api/intel/metrics` | R | Working | 20 scripted synthetic scenarios (`data/agent_eval/scenarios.json`) run the real graph + assistant on `ScenarioPorts`. First run exposed real gaps (industry/regional evidence bundled into one kind, no household cooking-hours signal, assistant missed "episode coming") — fixed in the engine. Final (`split: scripted_eval`, LLMs off): tool selection 1.0, assistant tool selection 1.0, evidence citation 1.0, unnecessary calls 0.0/run, p50 0.65 s, leading top-1 1.0 on 18 attribution scenarios, dismissal 1.0 on 2 faults. **Caveat:** the scenarios were written alongside the rules, so this checks the agents follow their rules, not independent attribution accuracy (the synthetic-test XGBoost numbers in B3 and real replays are better evidence) |
| B19 | MCP server | S | Working | MCP SDK 2.x `MCPServer` in `vayunetra_intel/mcp_server/`; 9 read-only tools (read-only hint): NAQI, forecast, episode risk, hotspots, fires, wind, regulations, incidents, investigation. `python -m vayunetra_intel.mcp_server` (stdio) or `--http 8002`. Tested with a real MCP client over stdio (pytest) and streamable HTTP |
| B20 | Langfuse tracing | S | Working | Behind `LANGFUSE_ENABLED` (+ keys): one trace per investigation, one event per agent step, one generation per LLM call via the public ingestion API (no SDK); metadata only unless `LANGFUSE_CAPTURE_IO=true`, then PII-masked; batched in the background, failures dropped. Tested against a mocked ingestion endpoint — **not tried with a real Langfuse project** (no keys) |

**B-P2 exit check (2026-11-29, live dev server, stub mode, LLMs off): 12/12.** Injected Diwali event → 43 streamed steps → `awaiting_approval` with two LP portfolios (₹1.5 lakh / ₹4 lakh) and greedy comparisons; approving the ₹4 lakh portfolio resumed the graph to `run_finished` in 3.3 s with a markdown plan citing NAAQS, NAQI, NCAP and GRAP (title + URL) and en/hi/te alerts; the Telugu web push was received by a local push service and decrypted (RFC 8291) to the exact Telugu alert; `/api/verification/{id}` returned effect, CI and warnings (Diwali stub: before/after only, no matching control, CI includes zero — stated in the warnings; Bhogi fixture: DiD −26.7 µg/m³ [−36.2, −18.4] vs Uppal); `/api/assistant/ask` answered in en and te with 6 citations; `/api/intel/metrics` served attribution (synthetic test top-1 0.84, top-3 0.93) and the agent evaluation. Not covered: a physical phone (needs D's service worker), live Gemini/Groq (no keys on this laptop), Supabase/pgvector (no credentials).

## B-P3 · Completion

| Item | Status | Evidence (2026-11-29) |
|---|---|---|
| DEMO_MODE cache warmed (Diwali run twice) | Done, with a caveat | Two identical Diwali runs with `DEMO_MODE=true` (stub ports): both paused at `awaiting_approval`, approved, `run_finished` (54 steps), identical hypotheses and wording. **The cache holds 0 entries** because this laptop has no Gemini/Groq key, so there were no LLM responses to cache; every call took the deterministic path (`ai_calls` provider `fallback`). On the demo machine with keys, run the Diwali investigation twice with `DEMO_MODE=true` to cache the LLM wording |
| Run completes with both providers forced off | Done | `FORCE_FAIL_GEMINI=true`, `FORCE_FAIL_GROQ=true`, `DEMO_MODE=false`: full run to `run_finished` with deterministic supervisor plan, explanations, report (4 citations) and template en/hi/te alerts; LP portfolio with greedy comparison |
| pytest | Green | **268 passed** (LLM providers mocked) |
| Completion checklist | All 8 ticked | Below |
| Bug found in B-P3 | Fixed | A live event at the fixture Diwali time was deduplicated into the canned fixture incident, so no investigation ran. Fixtures are now never merge targets; regression test added |

### Part B completion checklist

- [x] Every endpoint in master §8.2 returns contract-exact JSON. The final sweep validated 23/23 on the running server against the §7 models; `test_contract.py` covers it in CI.
- [x] Injected (stub) and A-streamed (http) events each open one incident and run the full graph to `awaiting_approval`. Stub: B-P1/B-P2 exit checks and B-P3 runs. http: verified live against A's dev server on 2026-11-29 (A's `construction_synthetic` event `evt-replay-W059-2026111004` opened one incident, 42 steps to `awaiting_approval`); not re-run at B-P3 because A's server was not running, and A-stream intake stays covered by `test_intake.py` with A's exact framing.
- [x] Approve → report with citations + en/hi/te alerts + web push (B-P2 exit check: Telugu push decrypted at a local push service).
- [x] Optimiser returns LP portfolio with greedy comparison (`method: lp`; optimal vs brute force in tests).
- [x] Verification returns effect, CI and warnings (Bhogi: DiD −26.7 µg/m³ [−36.2, −18.4] vs Uppal).
- [x] Runs end to end with LLMs forced off (`DEMO_MODE` + fallbacks): B-P3 forced-failure run.
- [x] No number in any LLM text that is absent from evidence (test): `test_verifier.py`, `test_graph.py` (invented "97 %" → loop), `test_report.py`, `test_brief.py`, `test_assistant.py`.
- [x] `pytest` green (268 passed); this file final.

### Honest gaps (for integration / the team)

| Gap | Why | What to do |
|---|---|---|
| B0.3 migration not applied | No Supabase credentials on this laptop | Apply `supabase/migrations/1001_intel.sql` (parses with the Postgres grammar), then set `DATABASE_URL` |
| B12 Partial | Official PDFs unreachable from this network; no Gemini key; pgvector not run | Run `scripts/fetch_regulations.py` with network + `GEMINI_API_KEY`, then `store_chunks` on Postgres |
| No live LLM calls | No Gemini/Groq keys here | Set keys and warm the DEMO_MODE cache (two Diwali runs) on the demo machine |
| Postgres checkpointer, Supabase Storage | No credentials | Exercise once after the migration |
| Web push on a physical phone | Needs D's service worker | Use `GET /api/push/vapid-public-key` and the payload format in contract notes |
| Diwali/Bhogi via A | A has not built those replays yet | Diwali demo runs on B's stub ports; A's `construction_synthetic` works in http mode |
| Ward ids | B fixtures use `kukatpally` etc.; A uses `W`+GHMC number live | In http mode B uses A's ids; only B's three fixture incidents keep short ids |
| Git identity | Commits are `Vidur-2007` (same as Part A) | Give a second account if Part B must be separate |
| Evaluation caveat | The 20 agent-eval scenarios were written alongside the rules | Treat B18 numbers as rule-following checks; B3's synthetic test split is the attribution number |

## How to run

```bash
# Python 3.11+. On laptop 1 the venv lives outside OneDrive: ~/.venvs/vayunetra-intel
pip install -r services/intel/requirements.txt
cd services/intel
uvicorn vayunetra_intel.dev_app:app --port 8001     # PORTS_MODE=stub by default; add --host 0.0.0.0 for LAN
PORTS_MODE=http uvicorn vayunetra_intel.dev_app:app --port 8001   # against A on 127.0.0.1:8000
python -m pytest                                      # LLM providers are mocked
python scripts/make_fixtures.py                       # regenerate fixtures (deterministic)
python scripts/train_attribution.py                   # synthetic events + XGBoost (B3)
python scripts/run_agent_eval.py                      # 20-scenario agent evaluation (B18)
python scripts/fetch_regulations.py                   # regulation PDFs + RAG index (B12)
python -m vayunetra_intel.mcp_server [--http 8002]    # read-only MCP server (B19)
```
