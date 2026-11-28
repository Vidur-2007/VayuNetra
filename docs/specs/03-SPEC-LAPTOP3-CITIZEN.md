# Laptop 3 — Part D (Citizen + Landing) and Integration

Branch `feat/citizen` · Folder `apps/web/` (plus root files and `scripts/`, `e2e/` at integration) · Dev server `:5173` · Progress `docs/progress/D.md`.
D builds the landing page and the citizen app, merges each part's PR when it is complete, and runs the final integration. Theme: **paper** (landing hero is full-bleed 3D). Read master spec §4, §7, §8, §12, §13 and §15 before starting.

Starter folders to read and adapt (restyle to master §12, rename to VayuNetra, never commit `starter/`): `starter/01-frontend-foundation` (app shell, providers, API client with mock/hybrid/live, hooks, i18n, PWA install, TTS, live events, auth with demo roles, motion presets, shadcn primitives), `starter/03-motion-3d-landing` (3D city point cloud, WebGL orb, landing sections), `starter/06-voice-multilingual` (voice input, speech output, script detection, Hindi/Telugu handling, WhatsApp share, install prompt), `starter/07-testing-deploy-tooling` (Playwright config, smoke/a11y/PWA tests, deploy and smoke scripts).

D is a **standalone Vite app** in `apps/web/` with its own copy of the contract (`src/contract/types.ts` = master §7.3 verbatim), mocks, tokens (paper values) and API client (`VITE_API_MODE`, `VITE_DATA_API` default `http://localhost:8000/api`, `VITE_INTEL_API` default `http://localhost:8001/api`). `base: '/'`. Until integration, touch nothing outside `apps/web/`. Tasks marked **R** are required; **S** are stretch.

Routes: `/` Landing · `/app/welcome` Onboarding · `/app` My Air · `/app/alerts` Alerts & Routes · `/app/report` Report & Ask · `/app/ward/:id` Ward report card. The landing links to `/authority/` (served by C's app after integration; until then show a "coming from the authority app" placeholder page inside D only).

## D-P0 · Toolkit and own scaffold (H0–H2)

| # | Task | R/S |
|---|---|---|
| D0.1 | Install the UI toolkit from master §12.1; read Apple, Stripe and Duolingo notes in awesome-design-md; write `docs/progress/D-design-notes.md` (one page) | R |
| D0.2 | `apps/web`: Vite + React 19 + TypeScript strict + Tailwind 4 + Motion + Lenis + TanStack Query + react-router + i18next (en/hi/te) + Leaflet + Recharts + three + @react-three/fiber + @react-three/drei + vite-plugin-pwa + html-to-image; fonts (master §12.4); tokens.css (paper, plus ink values for the landing hero) | R |
| D0.3 | `src/contract/types.ts` verbatim; API client + `endpoints.ts` for every route D uses; `useEventStream`; NAQI band helper; demo auth (citizen) | R |
| D0.4 | Mocks: Hyderabad wards, `AirNow` per ward, forecast, alerts, festival alert, a Diwali incident summary for the landing, assistant SSE answer with citations, report responses | R |
| D0.5 | Shared components: NaqiChip, BigNaqi, OriginBadge, ProvenanceLine (origin + provider + age), StateViews, ForecastStrip, PageTransition, LanguageSwitch | R |
| D0.6 | Playwright config (`chromium`, `msedge`, `mobile-chrome`) + one smoke test | R |

Exit: `npm run dev` in `apps/web` shows the landing placeholder and citizen routes in mock mode; build + smoke green.

## D-P1 · Citizen core and landing (H2–H11)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| D1 | **Onboarding** (Duolingo-style, one question per step): location (or choose ward), language (en/hi/te), alerts opt-in | — | R | Choices persist (localStorage, try/catch) |
| D2 | **My Air**: big NAQI number in band colour + band name, dominant pollutant, provenance line; 24 h forecast strip with interval; best time outside (lowest p50 daylight window); general precautions by band with link to official advisory (no medical advice); cigarette-equivalent (approximate, labelled, Berkeley Earth rule of thumb); nearby hotspots ≤ 5 km; "Turn on alerts" | 196–200, 206–208, 340 | R | Works in mock and hybrid at 360 px |
| D3 | **Alerts**: list from `/api/alerts`; school-commute alert setup (saved place + time); festival alerts; WhatsApp share link | 190, 192, 195, 202 | R | Alerts render; share opens WhatsApp |
| D4 | PWA: manifest, service worker (offline shell + last NAQI), install prompt; Web Push subscribe → `/api/push/subscribe` | 192 | R | Installable on Android Chrome; push arrives in hybrid |
| D5 | **Landing** (Stripe pacing, Apple motion, Aesop restraint): full-bleed R3F point cloud of Hyderabad coloured by ward NAQI drifting with real wind over a desaturated cloudy-sky photo; five sections What · Where · Why · Next · Do, each with one live element (city NAQI, hotspot count, current leading hypothesis summary, episode probability, last verified action); portal cards (Citizen, Authority); footer with data sources and "simulated data is always labelled" | 269 | R | LCP < 2.5 s on throttled mobile; reduced-motion still image |

## D-P2 · Report, ask, routes (H11–H19)

| # | Task | Features | R/S | Done when |
|---|---|---|---|---|
| D6 | **Report**: camera-first (photo, auto location, kind, optional text or voice), client-side compression, consent checkbox, status tracking received → checked → linked | 135, 209–210, 339, 345 | R | Report shows "linked to incident" (mock, then hybrid) |
| D7 | **Ask**: voice button (Web Speech API en-IN / hi-IN / te-IN) + text box → `/api/assistant/ask` SSE; streamed answer with citations; read aloud (speechSynthesis) | 284–285 | R | Telugu question answered with citations |
| D8 | **Routes**: two routes from the OSRM public demo server (straight-line fallback) scored by `/api/air/grid` along the path; exposure per route; lower one highlighted | 198, 201 | S | Two routes with exposure |
| D9 | **Ward report card** `/app/ward/:id`: weekly grade, trend, top probable source, actions taken; share image | 341 | S | Card shares as image |
| D10 | i18n completeness script (every key in en exists in hi and te) | 284 | R | Script passes |
| D11 | Switch to `VITE_API_MODE=hybrid` against laptop 1's dev servers (LAN IP in `.env.local`); log mismatches in `docs/contract-notes/D.md` | — | R | Citizen path works on real data where available |

## D-P3 · Completion (H19–H21)

Playwright tests in `apps/web/e2e` (landing loads, onboarding, My Air, alerts, report, ask) on chromium, msedge, mobile-chrome · Impeccable pass · all states checked · progress final.

### Part D completion checklist
- [ ] Landing, onboarding, My Air, Alerts, Report & Ask complete with all states
- [ ] Works in mock and hybrid mode at 360, 768, 1440 px
- [ ] PWA installable; push received
- [ ] en/hi/te complete (script passes)
- [ ] Nothing from master §12.9 avoid list (Impeccable pass done)
- [ ] Playwright green on chromium, msedge, mobile-chrome
- [ ] `docs/progress/D.md` final
→ Open PR `feat/citizen → main` titled "Part D complete".

---

## M · Merging completed parts (whenever a "Part X complete" PR appears)

1. Check the PR touches only that part's folders (master §5) and its completion checklist is ticked in the PR body.
2. Merge with `--no-ff` into `main`. Pull `main` locally.
3. Run that part's own tests on `main` (A/B: `pytest` in its service; C/D: `npm run build` + Playwright smoke in its app).
4. Post in the team chat: "Part X merged".

## I · Integration (after all four parts are merged) — branch `integrate/v1`

| # | Task |
|---|---|
| I1 | Root `package.json` with workspaces `apps/web`, `apps/authority`; root scripts `dev` (both apps + both APIs via `concurrently`), `build`, `test:e2e` |
| I2 | Backend: in `services/api/vayunetra_api/main.py` include `vayunetra_intel.api.router`; set `PORTS_MODE=inproc`; register `vayunetra_intel.on_pollution_event` with A's event bus at startup; root `requirements.txt` combining both services; one `.env.example` |
| I3 | Run all migrations (00xx then 10xx) on the Supabase project; seed with `services/api/scripts/demo_reset.py` and B's demo seed |
| I4 | Frontends: both apps use same-origin `/api` (`VITE_DATA_API=/api`, `VITE_INTEL_API=/api`, `VITE_API_MODE=live` with hybrid fallback in the demo build); landing's authority link → `/authority/` |
| I5 | `vercel.json`: build both apps (`apps/web` → `/`, `apps/authority` → `/authority/`), FastAPI as a Python function under `/api/*`; if the Python bundle exceeds Vercel's limit, deploy the API to a Render free web service and set the API base to its URL |
| I6 | Cross-app Playwright in `e2e/demo.spec.ts`: the full master §13 demo path from a cold start, on chromium, msedge, mobile-chrome |
| I7 | Fix integration issues only (contract mismatches, CORS, routing); log every decision in `docs/contract-notes/D.md` |
| I8 | Merge `integrate/v1` → `main`, tag `v1-integrated`, deploy, run the demo path on the deployed URL on Chrome, Edge and a phone |
| I9 | Optional cleanup: move duplicated contract types and tokens into `packages/` only if time allows and tests stay green |

## S · Submission

README (what VayuNetra does, architecture diagram, how to run, data sources and licences, simulated-data statement, team, screenshots, demo video link) · confirm no secrets, `starter/` or large binaries are in git · tag `v1.0` · push to the designated submission repository · upload PPT and video.
