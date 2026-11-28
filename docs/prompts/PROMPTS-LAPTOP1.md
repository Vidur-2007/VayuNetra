# Prompts — Laptop 1 · Part A (Data & ML) + Part B (AI Intelligence)

Two clones, two terminals, two Claude Code sessions on Claude account 1.

```bash
# once
git clone <repo-url> ~/vayunetra-a && cd ~/vayunetra-a && git checkout feat/data
git config user.name "<GitHub #1 name>" && git config user.email "<GitHub #1 email>"
cp -r <kit>/starter ./starter
git clone <repo-url> ~/vayunetra-b && cd ~/vayunetra-b && git checkout feat/intel
git config user.name "<GitHub #2 name>" && git config user.email "<GitHub #2 email>"
cp -r <kit>/starter ./starter
```
Push credentials: give each clone its own GitHub account (e.g. `git remote set-url origin https://<github-user>@github.com/<owner>/vayunetra.git` and sign in when prompted, or a fine-grained token per clone).

Paste one prompt per phase. Start the next phase only when the exit check passes. After a context reset use the RESUME prompt.

---

## Phase 0 · Own scaffold (H0–H2)

### Terminal A (`~/vayunetra-a`)
```
You are Part A (Data & ML) of VayuNetra on branch feat/data. Read docs/specs/00-MASTER-SPEC.md fully, then the Part A half of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md.
Rules: write only in services/api/, ml/, data/{geo,replay,history,snapshots,fixtures}/, supabase/migrations/00xx_*, docs/progress/A.md and docs/contract-notes/A.md. Never merge or pull other branches. Never commit starter/ or secrets.
Read starter/04-backend-core-ai-gateway and starter/05-ml-training-pipeline and adapt what fits (rename everything to VayuNetra).
Do A-P0 tasks A0.1–A0.4. Create docs/progress/A.md listing every A task with status Not built, and update it as you go.
Exit check: uvicorn vayunetra_api.main:app --port 8000 serves every endpoint in master §8.1 from contract-exact fixtures, and pytest is green. Commit "feat(data): own scaffold" and push to feat/data.
```

### Terminal B (`~/vayunetra-b`)
```
You are Part B (AI Intelligence) of VayuNetra on branch feat/intel. Read docs/specs/00-MASTER-SPEC.md fully (especially §2, §4.1, §6, §7, §8.2, §9), then the Part B half of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md.
Rules: write only in services/intel/, data/{synthetic_events,regulations,actions,agent_eval}/, supabase/migrations/10xx_*, docs/progress/B.md and docs/contract-notes/B.md. Never import Part A code; reach A only through ports.py. Never merge or pull other branches. Never commit starter/ or secrets.
Read starter/04-backend-core-ai-gateway and adapt the LLM gateway, providers, prompt-file pattern, cache, call log and PII masking (rename to VayuNetra).
Do B-P0 tasks B0.1–B0.5. Create docs/progress/B.md listing every B task with status Not built.
Exit check: uvicorn vayunetra_intel.dev_app:app --port 8001 serves every endpoint in master §8.2 from fixtures, PORTS_MODE=stub works, pytest is green with LLM providers mocked. Commit "feat(intel): own scaffold" and push to feat/intel.
```

## Phase 1 · Core (H2–H11)

### Terminal A
```
You are Part A on feat/data. Re-read the Part A section of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md and docs/progress/A.md.
Do A-P1 tasks A1–A10 in order. For each task: implement, add a pytest test, run it, commit "feat(data): <task>", push, and update docs/progress/A.md (Working / Partial / Mocked / Not built).
Hard rules: every stored or returned value carries full Provenance (master §7.1); simulated and replay rows are flagged at ingestion; NAQI follows master §11 exactly (Indian CPCB, never US AQI); provider failures fall back to snapshots marked stale.
As soon as A10 is done, write in docs/contract-notes/A.md which port functions are live and how to run the dev server, then push — Part B switches to PORTS_MODE=http against localhost:8000.
Exit check: replay diwali_2025 started and stepped emits exactly one pollution_event on the bus and on /api/stream; every master §8.1 endpoint returns real or replay data with provenance.
```

### Terminal B
```
You are Part B on feat/intel. Re-read the Part B section of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md and docs/progress/B.md.
Do B-P1 tasks B1–B8 in order. For each task: implement, add a pytest test (LLM providers mocked, ports in stub mode), commit "feat(intel): <task>", push, update docs/progress/B.md.
Hard rules: engines compute every number; the LLM only selects tools and writes explanations; every Evidence and Hypothesis carries provenance and evidence ids; contribution is a range with strength and a missing-evidence list; wording uses "leading hypothesis"/"probable", never "caused by" or a facility name.
When Part A's contract-notes say its ports are live (check with: git fetch && git show origin/feat/data:docs/contract-notes/A.md), run A's dev server from ~/vayunetra-a and switch to PORTS_MODE=http; keep stub mode tests passing.
Exit check: an event injected via /api/intel/dev/inject-event (and, in http mode, one arriving from A's /api/stream) opens one incident, the LangGraph run streams AgentStep events, and it stops at awaiting_approval with ranked hypotheses, evidence for/against and missing evidence; /api/mitigation/simulate returns consistent ranges.
```

## Phase 2 · Depth (H11–H19)

### Terminal A
```
You are Part A on feat/data. Do A-P2 tasks A11–A19 (required), then A20–A22 only if time allows.
Training uses a chronological split only, never random, and excludes the 2020 lockdown months from test. Store MAE, RMSE, bias and p10–p90 coverage per horizon against both persistence and CAMS in model_metrics; where the model loses to CAMS, serve CAMS for that horizon and say so in provenance.
Commit and push per task; update progress.
Exit check: /api/forecast returns p10/p50/p90 with baselines for the demo wards; /api/episodes shows the Diwali episode during replay with probability, start, peak, duration and graded stage; /api/trust/metrics and /api/trust/sources return real values; /api/weather/wind-field works; every port function in master §9.2 is implemented.
```

### Terminal B
```
You are Part B on feat/intel. Do B-P2 tasks B9–B18 (required), then B19–B20 only if time allows. Use PORTS_MODE=http against Part A's dev server where possible.
Optimiser: PuLP with budget, lead-time, department-capacity and exclusivity constraints, always with the greedy comparison. Verifier: reject hypotheses with fewer than two independent evidence kinds and any number not present in evidence; loop back at most twice. Reporter: markdown plan with regulation citations and alerts in en/hi/te. RAG over data/regulations with pgvector, citing title and URL. Verification: difference-in-differences with a matched control ward and bootstrap CI, raw before/after, weather-normalised trend, explicit warnings.
Commit and push per task; update progress.
Exit check: approving the Diwali incident with a chosen portfolio resumes the graph and produces a cited report, three-language alerts and a web push; /api/verification/{id} returns effect, CI and warnings; /api/assistant/ask answers with citations; /api/intel/metrics returns attribution and agent-evaluation numbers.
```

## Phase 3 · Completion (H19–H21)

### Terminal A
```
You are Part A. Do A-P3: write services/api/scripts/demo_reset.py (clears replay state, loads diwali_2025, warms snapshots), confirm every endpoint answers with the network off (stale flags), confirm /api/air/now under 300 ms when cached, run pytest, and finalise docs/progress/A.md honestly.
Then tick every item of the "Part A completion checklist" in the spec. If any item fails, fix it first. When all pass: push, and open a pull request feat/data → main titled "Part A complete" whose body is the ticked checklist (use gh pr create if available, otherwise print the exact text for me to paste on GitHub).
```

### Terminal B
```
You are Part B. Do B-P3: warm the DEMO_MODE cache by running the Diwali investigation twice; force both LLM providers to fail and confirm the run still completes with deterministic fallbacks; run pytest; finalise docs/progress/B.md honestly.
Then tick every item of the "Part B completion checklist" in the spec. If any item fails, fix it first. When all pass: push, and open a pull request feat/intel → main titled "Part B complete" whose body is the ticked checklist (gh pr create, or print the text for me to paste).
```

## After integration · Fixes (H21 → submission)

### Terminal A or B
```
You are Part <A|B> of VayuNetra. Laptop 3 has merged all parts and integrated them on main. Pull main into a new branch fix/<a|b>-<topic>. Run the full app (npm run dev at the repo root, or the commands in the root README), reproduce the issue I describe below, fix it inside your own folders only, add a test, push and open a PR to main titled "fix(<data|intel>): <topic>".
Issue: <describe>
```

### Terminal B · demo hardening on main
```
You are Part B on a fix/b-demo branch from main. With PORTS_MODE=inproc, run the full master §13 demo path twice from a cold start (services/api/scripts/demo_reset.py first), warm the DEMO_MODE cache for exactly that path, and confirm it completes with both LLM providers forced to fail. Push and open a PR "fix(intel): demo cache".
```

## RESUME (after a context reset)

### Terminal A
```
You are Part A (Data & ML) of VayuNetra on branch feat/data, resuming after a context reset. Read docs/specs/00-MASTER-SPEC.md, the Part A section of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md and docs/progress/A.md. Run git status and git log -10. Continue from the first task not marked Working; do not redo finished tasks.
```

### Terminal B
```
You are Part B (AI Intelligence) of VayuNetra on branch feat/intel, resuming after a context reset. Read docs/specs/00-MASTER-SPEC.md, the Part B section of docs/specs/01-SPEC-LAPTOP1-DATA-AI.md and docs/progress/B.md. Run git status and git log -10. Continue from the first task not marked Working; do not redo finished tasks.
```
