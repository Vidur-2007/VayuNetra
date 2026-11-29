# Part D — Contract notes

No additive contract changes yet (D0.3 copied master §7.3 verbatim into `apps/web/src/contract/types.ts`).

## Decisions made without a spec answer (to revisit once A/B exist)

- **Demo auth.** The citizen route list (master §12.8) has no login screen, so D0.3 implements "demo auth" as a
  stable anonymous citizen id persisted to `localStorage` (`vn.citizenId`), not a full auth provider. If B's
  `/api/push/subscribe` or `/api/reports` end up needing a bearer token even for anonymous citizens, this will
  need a token exchange step — flagging for B's contract.
- **`/api/reports` body shape — resolved in D6.** `createReport` now always sends `multipart/form-data`
  (`kind`, `lat`, `lng`, `text`, `lang`, `consent`, `photo`), matching master §8.2 exactly. The mock
  handler (`mocks/index.ts`) reads the same `FormData` shape, so mock and hybrid/live take the same
  code path — nothing to special-case at D11.
- **Authority link before integration.** The landing's "Open the city map" primary action and the "Authority"
  portal card both route to `/authority` inside `apps/web`, rendering a placeholder page (master §3-SPEC-LAPTOP3
  explicitly allows this "until then" placeholder). At integration this route is superseded by the real mount
  of C's app at `/authority/` — this placeholder route should be deleted then, not merged into C's routing.
- **Two-origin dev mode.** `lib/api/client.ts` resolves `data`-service calls against `VITE_DATA_API` and
  `intel`-service calls against `VITE_INTEL_API` independently (both default to `localhost:8000`/`:8001`).
  No mismatches logged yet since A and B are not running — this section will fill in during D11 (hybrid
  against laptop 1's dev servers).

- **Web Push needs a VAPID public key from B.** `POST /api/push/subscribe` exists in `endpoints.ts`
  and the client-side flow (`lib/pwa/push.ts`) is fully wired (permission request, service worker
  push subscription, posting it to B), but there is no VAPID key yet. `VITE_VAPID_PUBLIC_KEY` is
  read from the env and the flow degrades to "permission granted, nothing subscribed" when it's
  unset, so nothing breaks today — just flagging that D11 needs B to hand over the public key (and
  presumably its corresponding private key stays server-side only, never in `.env.example`).

## D11 — hybrid mode (2026-11-29)

`apps/web/.env.local` set to `VITE_API_MODE=hybrid`, `VITE_DATA_API=http://127.0.0.1:8000/api`,
`VITE_INTEL_API=http://127.0.0.1:8001/api` (A and B run on this same machine in this environment,
not a separate laptop 1 — confirmed with the user). **Neither port 8000 nor 8001 is actually
listening yet** — A and B haven't been built/started in this environment this session, so there is
no real data to run the citizen path against yet.

What *was* verified: the hybrid-mode machinery itself, end to end. With both ports unreachable,
every live call (`/air/now`, `/forecast`, `/hotspots`) fails with a connection error, `shouldFallback`
in `lib/api/client.ts` correctly classifies that as a fallback case, each one transparently retries
through the mock router, the "mock data" badge appears, and My Air renders exactly as it does in
pure mock mode — no broken UI, no unhandled rejection. So the contract-mismatch logging this section
exists for has nothing to log yet; once A and B are actually running on this machine, re-run the
citizen path (onboarding → My Air → Alerts → Report → Ask) and log every mismatch here before
fixing it in the same commit.

## Routes D calls today

Data (A): `GET /meta/wards`, `GET /air/now`, `GET /air/wards`, `GET /forecast`, `GET /hotspots` (stub, returns `[]`), `GET /episodes` (stub, returns `[]`).
Intel (B): `GET /alerts`, `POST /push/subscribe`, `POST /reports` (multipart), `GET /reports`, `POST /assistant/ask` (SSE).

All verified in mock mode; hybrid-mode fallback verified as above. No contract mismatch has been
observed yet because no real server has been reachable to compare against.

## Integration v1 (branch `integrate/v1`, 2026-11-29) — laptop 3 spec §I

Done on laptop 1 at the team's request; every decision below is logged here as I7 requires.

**I1 · Root workspace.** `package.json` with workspaces `apps/web`, `apps/authority`. Scripts: `setup:api` (root Python 3.11 venv + `requirements.txt`), `dev` (backend + both apps via `concurrently`), `build`, `test:api`, `test:e2e`. `scripts/dev-api.mjs` and `scripts/py.mjs` pick `.venv/Scripts` or `.venv/bin`, so Windows and macOS both work.

**I2 · One backend.** `services/api/vayunetra_api/integration.py` mounts `vayunetra_intel.router` in A's app, forces `PORTS_MODE=inproc` (http mode would call the same server), registers `on_pollution_event` on A's event bus at startup, and loads B's persisted incidents and reports (what B's `dev_app` did). B's `ApiException` keeps B's error envelope; A's generic HTTP handler would otherwise flatten B's codes. Switch off with `MOUNT_INTEL=false`. Root `requirements.txt` = both services, **Python 3.11** (B needs it), `scikit-learn==1.7.2` pinned for A's saved models. One root `.env.example`. Shared env names (`DATABASE_URL`, `SUPABASE_*`, `ALLOWED_ORIGINS`, `SSE_HEARTBEAT_S`) reach both parts, which is intended: one Supabase project.

**I4 · Same origin.** `apps/*/.env.development` and `.env.production` (committed, no secrets): `VITE_API_MODE=hybrid`, `VITE_DATA_API=/api`, `VITE_INTEL_API=/api`. A developer's `.env.local` still overrides them. Dev: the citizen app (`:5173`) proxies `/api` → `:8000` and `/authority` → `:5174`. The authority app proxies `/api` → `:8000` too. Landing's authority links are now real `<a href="/authority/">`; the placeholder page is removed.

**I6 · Cross-app e2e.** `e2e/demo.spec.ts` (`npm run test:e2e`): the master §13 path from a cold start on the integrated stack. Every page asserts that no `/api` call failed, because a failure is what makes a hybrid app fall back to mocks. Green on chromium and msedge. On mobile-chrome the citizen check runs, and the full path is skipped by design.

**I7 · Mismatches found and fixed.**
| Where | Problem | Fix |
|---|---|---|
| C `pages/Forecast.tsx` | default target `W-KKP-01` / `st-sanathnagar` (A's P0 fixture ids) → 404 live, mock fallback | default = first of [live id, mock id] that the API actually lists (`W121` Kukatpally, `cpcb-site_294` in replay), else the first listed |
| D `mocks/data/wards.ts` (+ airnow, alerts, forecast mocks, e2e) | citizen wards `w-secunderabad` … unknown to A → 404 live | ids replaced by the GHMC ward containing each locality (`W150` Secunderabad area, `W149` Begumpet, `W078` Abids area, `W121` Kukatpally, `W107` Madhapur, `W032` Charminar area, `W012` L.B. Nagar area, `W010` Uppal); labels unchanged |
| B verification | `GET /api/verification/{id}` answers 404 until actions are assigned | not a mismatch: C's client already shows it as "not verified yet" without falling back; the e2e test allows exactly this answer |
| Demo cold start | B dedupes by event id, so a second Diwali replay found the already-approved incident | additive `POST /api/dev/demo-reset` (A, off with `ENABLE_DEV_ROUTES=false`): stops the replay, restores B's demo seed with B's own `store.reset()` / `reset_seen()`, deletes only B's persisted **replay** incidents (citizen reports are unlinked, not deleted). `services/api/scripts/demo_reset.py` calls it. **Part B:** you may want to own this as `POST /api/intel/dev/reset` |

**For Part B (not an integration fix):** in the integrated Diwali run, B's leading hypothesis is "industry" (medium), ahead of "other". Diwali fireworks are biomass/other combustion, so it's worth a look in B's attribution.

**Not done here (needs accounts or credentials):** I3 migrations on Supabase (no `DATABASE_URL`); I5 `vercel.json` / Render deployment (the combined Python bundle, with lightgbm, sklearn, xgboost and langgraph, is far above Vercel's function limit, so per I5 the API goes to Render); I8 deploy and `v1-integrated` tag after the PR is merged.

## Landing redesign (branch feat/citizen-landing-redesign)

- `/` rebuilt to the editorial paper/ink design: illustrated city scene (2D canvas, `pages/landing/scene.ts`), particle morph (three.js, `Morph.tsx`), pinned five-step story (`Story.tsx`), "Your street" tool (`Street.tsx`), people cards, number tickers, report box, portals, wordmark footer. Replaces the WebGL ward point-cloud hero (`CityCloud.tsx`, `CloudTexture.tsx` removed).
- No invented numbers: hero tiles, story chips, the street tool and the tickers read A's `/meta/wards`, `/air/wards`, `/hotspots` and `/forecast?kind=ward&pollutant=naqi`. Unknown values show "–".
- Report box hands its text to `/app/report?text=…` (Report.tsx reads it as the initial description).
- Negative letter-spacing only under `:lang(en)`; hi/te keep master §12.4's zero tracking.
- e2e: `landing.spec.ts` rewritten for the new page; the smoke test no longer visits `/authority` (the authority app since integration v1).
- Theme merge ("The air, made visible"): the page now opens with a pinned 620vh sensor track (`SensorTrack.tsx`, `track.css`): a three.js sensor over a smog/clear Hyderabad skyline (cursor reveals the clear day), then the five pollutants, a phone alert in en/te/hi and a night pedestal. The hero card shows the live worst ward (NAQI, band, PM2.5/PM10/NO₂, forecast peak and best hour); alerts are built from that same forecast.
- `theme.css` (loaded last) re-skins every earlier section in the new theme: Fraunces + Manrope, paper `#f3efe7`, neem `#2f6b4f`, glass pill nav that turns dark over `[data-dark]` sections, and a dark "sheet" footer that now holds the report box.
- Phones (≤760px): the nav keeps language + Authority; "Open the app" moves into the hero under the ward card. The WebGL canvas hides itself while the track is off screen.
