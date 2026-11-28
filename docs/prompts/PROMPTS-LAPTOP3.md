# Prompts — Laptop 3 · Part D (Citizen + Landing) and Integration

One clone, one Claude Code session on Claude account 2. Laptop 3 also merges completed parts and runs the final integration.

```bash
git clone <repo-url> ~/vayunetra-d && cd ~/vayunetra-d && git checkout feat/citizen
git config user.name "<GitHub #4 name>" && git config user.email "<GitHub #4 email>"
cp -r <kit>/starter ./starter
```

Paste one prompt per phase. Start the next only when the exit check passes. MERGE is reused every time a "Part X complete" PR appears. After a context reset use RESUME.

---

## Phase 0 · Toolkit and own scaffold (H0–H2)

```
You are Part D (Citizen + Landing, and integration lead) of VayuNetra on branch feat/citizen. Read docs/specs/00-MASTER-SPEC.md fully (especially §4, §7, §8, §12, §13, §15) and docs/specs/03-SPEC-LAPTOP3-CITIZEN.md.
Rules until integration: write only in apps/web/, docs/progress/D.md, docs/progress/D-design-notes.md and docs/contract-notes/D.md. apps/web is a standalone Vite app with its own package.json, contract copy, mocks, tokens and API client. Never merge or pull other branches except through the MERGE prompt. Never commit starter/ or secrets.
First install the UI toolkit from master §12.1 on this machine (Taste skill, Impeccable, MotionSites skill, reanimate as Claude Code skills; @playwright/cli), read the Apple, Stripe and Duolingo notes in awesome-design-md, and write docs/progress/D-design-notes.md.
Then read starter/01-frontend-foundation, starter/03-motion-3d-landing, starter/06-voice-multilingual and starter/07-testing-deploy-tooling and adapt what fits, restyled to master §12 (paper theme) and renamed to VayuNetra.
Do D-P0 tasks D0.2–D0.6. Create docs/progress/D.md listing every D task with status Not built.
Exit check: npm run dev in apps/web shows the landing placeholder and all citizen routes in mock mode; npm run build and the Playwright smoke test pass. Commit "feat(citizen): own scaffold" and push.
```

## Phase 1 · Citizen core and landing (H2–H11)

```
You are Part D on feat/citizen. Re-read docs/specs/03-SPEC-LAPTOP3-CITIZEN.md, master §12 and docs/progress/D.md.
Do D-P1 tasks D1–D5 in order, in mock mode, on the paper theme. Use the Taste skill for each screen and the MotionSites skill for the landing scroll story.
One primary action per screen; NAQI colour only for data and always with the band name; origin badges on every number; no item from master §12.9. The 3D city cloud is a lazy chunk with DPR ≤ 1.5, paused off-screen, with a still image for reduced motion or no WebGL.
For each task: build, take Playwright CLI screenshots at 360, 768 and 1440 px and review them against master §12.9, commit "feat(citizen): <task>", push, update progress.
Exit check: onboarding → My Air → Alerts work in mock mode at 360 px; the landing's LCP is under 2.5 s on a throttled mobile profile; the PWA installs.
```

## Phase 2 · Report, ask, routes (H11–H19)

```
You are Part D on feat/citizen. Do D-P2 tasks D6, D7, D10 and D11 (required), then D8 and D9 only if time allows.
For D11, ask me for laptop 1's LAN IP, put VITE_API_MODE=hybrid, VITE_DATA_API=http://<ip>:8000/api and VITE_INTEL_API=http://<ip>:8001/api in apps/web/.env.local (git-ignored), run the citizen path against real data, and log every contract mismatch and its fix in docs/contract-notes/D.md.
Commit and push per task; update progress.
Exit check: a citizen report shows "linked to incident"; a Telugu voice question gets a streamed answer with citations read aloud; the i18n script passes.
```

## Phase 3 · Completion (H19–H21)

```
You are Part D. Do D-P3: write Playwright tests in apps/web/e2e (landing, onboarding, My Air, alerts, report, ask) for chromium, msedge and mobile-chrome and make them pass; run the Impeccable skill over the landing and citizen screens and fix everything it flags against master §12.9; verify every empty/error/stale state; finalise docs/progress/D.md honestly.
Then tick every item of the "Part D completion checklist". Fix anything that fails. When all pass: push and open a pull request feat/citizen → main titled "Part D complete" with the ticked checklist as the body (gh pr create, or print the text for me to paste).
```

## MERGE · Each time a "Part X complete" PR appears

```
You are the integration lead of VayuNetra. A pull request "Part <X> complete" from branch <branch> is open.
Follow section M of docs/specs/03-SPEC-LAPTOP3-CITIZEN.md: git fetch --all; list the files the branch changes versus main and confirm every one is inside Part <X>'s folders from master §5 (stop and tell me if not); confirm the completion checklist is ticked in the PR body; merge with git checkout main && git pull && git merge --no-ff origin/<branch> -m "merge: Part <X> complete"; push main; then run that part's own tests on main (A or B: pytest in its service; C or D: npm ci, npm run build and the Playwright smoke test in its app). Report the result. Then switch back to my working branch.
```

## INTEGRATION · After all four parts are merged (H21–H23)

```
You are the integration lead of VayuNetra. All four parts are merged into main. Create branch integrate/v1 from main and do section I of docs/specs/03-SPEC-LAPTOP3-CITIZEN.md, tasks I1–I8, in order.
You may now edit any folder, but only to integrate: wiring, configuration, routing, contract mismatches. Do not add features. Log every decision in docs/contract-notes/D.md.
Specifically: root workspaces and scripts; mount vayunetra_intel.api.router in vayunetra_api.main and register vayunetra_intel.on_pollution_event on A's event bus at startup; PORTS_MODE=inproc; combined requirements and one .env.example; run all migrations (00xx then 10xx) on the Supabase project and seed with demo_reset.py; both apps on same-origin /api; vercel.json serving apps/web at /, apps/authority at /authority/ and FastAPI at /api/* (fall back to a Render free web service for the API if the Python bundle is too large); e2e/demo.spec.ts covering the full master §13 demo path from a cold start on chromium, msedge and mobile-chrome.
When everything passes locally: merge integrate/v1 into main, tag v1-integrated, push, deploy, and run the demo path on the deployed URL. Ask me for any keys or dashboard steps you cannot do yourself, and tell everyone in one line that fixes now go on fix/ branches from main.
```

## FIX MERGES (after integration)

```
You are the integration lead. Merge the open fix/ pull requests into main one at a time: for each, check its files stay inside the owner's folders, merge --no-ff, run npm run build, the services' pytest and e2e/demo.spec.ts on chromium; if anything fails, revert that merge and tell me which PR broke what. Redeploy after the last merge.
```

## SUBMISSION (H28–H30)

```
You are the integration lead. Do section S of docs/specs/03-SPEC-LAPTOP3-CITIZEN.md: write README.md (what VayuNetra does in two sentences, the five questions, architecture diagram, screenshots of each screen, how to run locally, deployed URL, data sources with licences, a clear statement of what is simulated or replayed, tech stack, team); scan git for secrets, starter/, .env files and binaries over 50 MB and remove any from history if found; run the full Playwright suite once more; tag v1.0; push to the submission repository I give you. Print a final checklist of deliverables (PPT, 5-minute video, repo URL, deployed URL) for me to tick.
```

## RESUME

```
You are Part D (Citizen + Landing, integration lead) of VayuNetra, resuming after a context reset. Read docs/specs/00-MASTER-SPEC.md, docs/specs/03-SPEC-LAPTOP3-CITIZEN.md and docs/progress/D.md. Run git status, git branch and git log -10 to see whether you are in Part D work, a merge, or integration. Continue from the first unfinished task; do not redo finished work.
```
