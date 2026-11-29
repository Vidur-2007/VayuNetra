# Progress — Part B (AI Intelligence)

Branch `feat/intel` · Folder `services/intel/` · Dev server `uvicorn vayunetra_intel.dev_app:app --port 8001`
Status key (master §14): **Working** / **Partial** / **Mocked** / **Not built**, checked in the running app.

Last updated: 2026-11-29 (end of B-P2)

## B-P0 · Own scaffold

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| B0.1 | Package `vayunetra_intel`: config, db, schemas, `api.router`, `dev_app`, requirements, `.env.example` | R | Working | `schemas.py` = master §7 with `extra='forbid'`; unset optionals omitted from JSON |
| B0.2 | `ports.py` with §9.2 signatures; `stub` / `http` / `inproc` adapters; `PORTS_MODE` | R | Working | stub = own fixtures; http tested against a mocked A; inproc raises a clear error until integration |
| B0.3 | `supabase/migrations/1001_intel.sql` | R | Partial | Parses with the Postgres grammar (pglast); **not yet applied** to the team Supabase project (no credentials on this clone yet) |
| B0.4 | LLM gateway (Gemini + Groq), prompt files, cache, call log, `DEMO_MODE`, PII masking | R | Working | Tested with providers mocked at `httpx.post`; no live key used yet |
| B0.5 | Every §8.2 endpoint stubbed from fixtures; `tests/test_contract.py` | R | Working | 27/27 endpoint smoke checks on the live dev server; 88 pytest tests green |

## B-P1 · Investigation loop

| # | Task | R/S | Status | Notes |
|---|---|---|---|---|
| B1 | Tools `tools/*.py` via ports | R | Working | All 14 tools in `tools/` registry, tested with stub ports (`tests/test_tools.py`). Traffic is simulated and labelled; `search_regulations` uses curated excerpts in `data/regulations/excerpts.json` until B12 |
| B2 | Evidence fusion `engines/evidence.py` | R | Working | 11 deterministic signals → Evidence with supports/contradicts, strength and lineage; softmax evidence scores; missing-evidence lists. One test scenario per category + determinism (`tests/test_evidence.py`) |
| B3 | Attribution `engines/attribution.py` (XGBoost on synthetic events) | R | Working | 3 000 synthetic events (`data/synthetic_events/make_events.py`, 6 % label noise, missing values). XGBoost + temperature calibration; **synthetic test split: top-1 0.84, top-3 0.93** (majority baseline 0.18). Blend α=0.5 with evidence scores; ranges widen with weaker strength; TreeSHAP top features; metrics in `intel_metrics` and `/api/intel/metrics`. Not field-validated |
| B4 | LangGraph graph `agents/graph.py` | R | Working | Master §6.1 topology: supervisor → data_agent → sensor_validation (fault → dismissed) → `Send` ×3 parallel (weather_transport, source_attribution, forecast_agent) → join → mitigation_agent → verifier (loop ≤ 2, widens search) → `interrupt` at human_approval → reporter. Pydantic `InvestigationState`; InMemorySaver locally, PostgresSaver with a Postgres `DATABASE_URL` (not yet exercised against Supabase). Steps persisted to `agent_steps` and streamed. mitigation_agent returns no portfolios until B8 |
| B5 | Event intake `on_pollution_event` (dedupe, start run; stub + http subscriber) | R | Working | inject-event (stub) and `StreamSubscriber` on A's `/api/stream` (http; reconnect + Last-Event-ID), tested against A's exact SSE framing. Dedupe by event id and ward + pollutant ≤ 3 h. **Verified live (2026-11-29)** against A's dev server: A's `construction_synthetic` replay emitted `evt-replay-W059-2026111004`, B opened one incident and the graph ran over A's real ports to `awaiting_approval` |
| B6 | Incident + investigation APIs, SSE with heartbeat, `/api/intel/stream` | R | Working | Live runs followed over SSE (steps appear as they happen; heartbeat 15 s; Last-Event-ID resume); `incident_opened` / `incident_updated` / `alert_created` on `/api/intel/stream`. Write-through persistence of incidents, investigations, evidence, hypotheses, portfolios, reports, agent_steps (same columns as `1001_intel.sql`), reloaded on startup; paused runs resume from a persistent checkpoint. Verified on SQLite only |
| B7 | Action catalogue `data/actions/actions.json` (14 actions) | R | Working | 14 spec actions with effect ranges (fraction of targeted contribution), ₹ cost, lead time, Hyderabad department; every one `is_assumption` with a basis note. Planning extras (active hours, exclusivity, department capacity) kept outside the contract. Served by `/api/mitigation/actions` |
| B8 | Scenario engine `engines/mitigation.py`, `/api/mitigation/simulate` | R | Working | Interval arithmetic (contribution range × combined effect range × baseline PM2.5, capped at 100 %); forecast p10/p50/p90 scaled over each action's lead time and active hours; NAQI-after via CPCB PM2.5 band helper. mitigation_agent proposes ₹3 lakh / ₹6 lakh portfolios (greedy until B9; lead time, exclusivity, department capacity respected). Approving a graph run resumes it → report + assignments + citizen alert. Tests check exactness, ordering, monotonicity and lead-time shape |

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

| Item | Status |
|---|---|
| DEMO_MODE cache warmed (Diwali run twice) | Not built |
| Run completes with both providers forced off | Not built (gateway-level fallbacks tested for every task) |
| Completion checklist ticked | Not built |

## How to run

```bash
# Python 3.11+. On laptop 1 the venv lives outside OneDrive: ~/.venvs/vayunetra-intel
pip install -r services/intel/requirements.txt
cd services/intel
uvicorn vayunetra_intel.dev_app:app --port 8001     # PORTS_MODE=stub by default
python -m pytest                                      # LLM providers are mocked
python scripts/make_fixtures.py                       # regenerate fixtures (deterministic)
```
