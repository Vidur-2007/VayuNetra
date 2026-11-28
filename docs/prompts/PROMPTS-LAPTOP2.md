# Prompts — Laptop 2 · Part C (Authority Platform)

One clone, one Claude Code session on Claude account 2.

```bash
git clone <repo-url> ~/vayunetra-c && cd ~/vayunetra-c && git checkout feat/authority
git config user.name "<GitHub #3 name>" && git config user.email "<GitHub #3 email>"
cp -r <kit>/starter ./starter
```

Paste one prompt per phase. Start the next phase only when the exit check passes. After a context reset use RESUME.

---

## Phase 0 · Toolkit and own scaffold (H0–H2)

```
You are Part C (Authority Platform) of VayuNetra on branch feat/authority. Read docs/specs/00-MASTER-SPEC.md fully (especially §4, §7, §8, §12, §13) and docs/specs/02-SPEC-LAPTOP2-AUTHORITY.md.
Rules: write only in apps/authority/, docs/progress/C.md, docs/progress/C-design-notes.md and docs/contract-notes/C.md. apps/authority is a standalone Vite app with its own package.json, contract copy, mocks, tokens and API client. Never merge or pull other branches. Never commit starter/ or secrets.
First install the UI toolkit from master §12.1 on this machine (Taste skill, Impeccable, MotionSites skill, reanimate as Claude Code skills; @playwright/cli), read the Linear and Notion notes in awesome-design-md, and write docs/progress/C-design-notes.md.
Then read starter/01-frontend-foundation and starter/02-dashboard-kit and adapt what fits, restyled to master §12 (ink theme) and renamed to VayuNetra.
Do C-P0 tasks C0.2–C0.7. Create docs/progress/C.md listing every C task with status Not built.
Exit check: npm run dev in apps/authority shows the shell and all six routes in mock mode; npm run build and the Playwright smoke test pass. Commit "feat(authority): own scaffold" and push.
```

## Phase 1 · Core screens (H2–H11)

```
You are Part C on feat/authority. Re-read docs/specs/02-SPEC-LAPTOP2-AUTHORITY.md, master §12 and docs/progress/C.md.
Do C-P1 tasks C1–C4 in order, in mock mode, on the ink theme. Use the Taste skill while designing each screen.
Every screen has loading skeleton, empty, error with retry, stale and success states. Every number shows unit, age and an origin badge. Contribution is always a RangeBar, never a pie or a single percentage. In the Agent Command Center a node or edge changes state only when its SSE event arrives — build and test it against the recorded stream in src/mocks.
For each task: build, take Playwright CLI screenshots at 360, 768 and 1440 px and review them against master §12.9, commit "feat(authority): <task>", push, update progress.
Exit check: City Map (all layers + drawer), Agent Command Center (recorded stream end to end) and Forecast (Diwali episode) work in mock mode with all states.
```

## Phase 2 · Decisions and trust (H11–H19)

```
You are Part C on feat/authority. Do C-P2 tasks C5–C9 (required), then C10–C12 only if time allows.
Mitigation Studio shows three separately labelled outputs: estimated immediate impact, forecast impact under assumptions, observed impact after action. Every cost and effect is visibly an editable assumption.
For C9, ask me for laptop 1's LAN IP, put VITE_API_MODE=hybrid, VITE_DATA_API=http://<ip>:8000/api and VITE_INTEL_API=http://<ip>:8001/api in apps/authority/.env.local (git-ignored), run the demo path against real data, and log every contract mismatch and its fix in docs/contract-notes/C.md (fix on your side; if Part A or B must change, write it there and tell me).
Commit and push per task; screenshots per screen; update progress.
Exit check: City Map → incident → Command Center → approve with an optimiser portfolio → Incident Command → verification card → Trust Centre works in mock mode, and in hybrid mode wherever laptop 1 already serves data.
```

## Phase 3 · Completion (H19–H21)

```
You are Part C. Do C-P3: write Playwright tests in apps/authority/e2e (map loads, incident opens, Command Center completes the recorded stream, optimiser returns, approve, Incident Command closes with verification, Trust Centre numbers present) for chromium, msedge and mobile-chrome and make them pass; run the Impeccable skill over all six screens and fix everything it flags against master §12.9; verify every empty/error/stale state; finalise docs/progress/C.md honestly.
Then tick every item of the "Part C completion checklist". Fix anything that fails. When all pass: push and open a pull request feat/authority → main titled "Part C complete" with the ticked checklist as the body (gh pr create, or print the text for me to paste).
```

## After integration · Fixes (H21 → submission)

```
You are Part C of VayuNetra. Laptop 3 has merged and integrated all parts on main. Create branch fix/c-<topic> from main, run the whole app from the repo root, reproduce the issue below, fix it inside apps/authority only, add or update a Playwright test, push and open a PR to main titled "fix(authority): <topic>".
Issue: <describe>
```

```
You are Part C on branch fix/c-demo from main. Run the master §13 demo path on the integrated app five times from a cold start on Chrome and Edge, and at 360 px. Fix any glitch inside apps/authority (timing, empty flashes, layout shifts, unreadable numbers). Then help me record the 5-minute demo: print a shot list with exact clicks and the line to say at each step, timed to master §13.
```

## RESUME

```
You are Part C (Authority Platform) of VayuNetra on branch feat/authority, resuming after a context reset. Read docs/specs/00-MASTER-SPEC.md (§12 especially), docs/specs/02-SPEC-LAPTOP2-AUTHORITY.md and docs/progress/C.md. Run git status and git log -10. Continue from the first task not marked Working; do not redo finished tasks.
```
