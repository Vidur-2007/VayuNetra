# Part D — Citizen + Landing — Progress

Legend: **Working** · **Partial** · **Mocked** · **Not built**. Checked in the running app (`npm run dev` in `apps/web`, mock mode unless noted).

## D-P0 · Toolkit and own scaffold (H0–H2)

| # | Task | Status | Notes |
|---|---|---|---|
| D0.1 | UI toolkit install + design notes | Working | `~/.claude/skills/{design-taste-frontend,impeccable,motionsites-web-builder,reanimate}`; `docs/progress/D-design-notes.md` written (Apple/Stripe read; no Duolingo design.md exists in awesome-design-md, used master spec instead) |
| D0.2 | `apps/web` scaffold (Vite+React19+TS strict+Tailwind4+Motion+Lenis+TanStack Query+react-router+i18next+Leaflet+Recharts+three+R3F+drei+vite-plugin-pwa+html-to-image); fonts; tokens.css | Working | `npm run build` and `npm run dev` both green. Lenis wired into the landing as of D5; Leaflet still unused (no map screen built yet) |
| D0.3 | `contract/types.ts` verbatim; API client + endpoints.ts; `useEventStream`; NAQI band helper; demo auth | Working | Demo auth is a persisted anonymous citizen id (no login screen exists in the citizen route list); `useEventStream` polls in mock mode, opens two `EventSource`s in hybrid/live (untested against real SSE yet — A/B not running) |
| D0.4 | Mocks: wards, AirNow, forecast, alerts, festival alert, Diwali landing summary, assistant SSE, report responses | Working | 8 Hyderabad wards; deterministic per-ward generators |
| D0.5 | Shared components: NaqiChip, BigNaqi, OriginBadge, ProvenanceLine, StateViews, ForecastStrip, PageTransition, LanguageSwitch | Working | |
| D0.6 | Playwright config (chromium, msedge, mobile-chrome) + smoke test | Working | 21/21 passing across all three projects |

**Exit check (Phase 0): PASSED.** `npm run dev` shows the landing and all citizen routes in mock mode; `npm run build` and the Playwright smoke test both pass.

## D-P1 · Citizen core and landing (H2–H11) — started ahead of schedule during P0

| # | Task | Status | Notes |
|---|---|---|---|
| D1 | Onboarding (location/ward, language, alerts opt-in) | Working | One-question-per-step flow, persists to localStorage; choice tiles get a press/entrance micro-animation (Taste skill rule 5) and a per-step fade/rise transition; reviewed at 360/768/1440 — no §12.9 items, equal centring, 44px targets held |
| D2 | My Air | Working | Big NAQI (pollutant labels now PM2.5/NO₂/etc, not raw codes), forecast strip, cigarette-equivalent, precautions link, hotspots list (origin badge per row) and "Turn on alerts" all render from mocks; best-time-outside computed; i18n'd empty state; cards fade in staggered on mount; reviewed at 360/768/1440 — no §12.9 items. Fixed a real bug found during screenshot review (see note below). Real hybrid-mode check still pending (D11) |
| D3 | Alerts | Working | List + WhatsApp share, now i18n'd alert-kind labels and staggered entrance; school-commute alert setup form built (ward + time, persisted to localStorage, inline saved confirmation). Reviewed at 360/768/1440 — no §12.9 items |
| D4 | PWA | Working | Manifest validated (name/icons/start_url/display), service worker registers and activates (checked on a built preview server); install banner (global chrome, not a per-screen action) shows on `beforeinstallprompt` with an iOS "Add to Home Screen" hint fallback; "Turn on alerts" now also requests Notification permission and calls Web Push subscribe when a VAPID key is configured (`VITE_VAPID_PUBLIC_KEY`, not set until B issues one — degrades to "permission granted, no subscription sent" meanwhile); My Air falls back to the last cached AirNow (marked stale) when offline and no cache-first network response exists |
| D5 | Landing | Working | Five sections restructured to Stripe pacing (one claim per section, full-width, alternating surface tone, viewport-triggered reveal — MotionSites `scroll.md` recipe); Lenis wired (landing only, off under reduced motion); real still-image hero fallback (`public/hero-fallback.jpg`, a generated approximation of the point cloud) replaces the empty div; LCP measured at 2.40-2.44s across 4 runs on a throttled mobile profile (`scripts/measure-lcp.mjs`) — **under the 2.5s budget but by a narrow ~70-100ms margin**, worth tightening in the Phase 3 performance pass. Fixed a real bug found during review: long-sentence values (the hypothesis, the verified action) were set in Geist Mono, which master §12.4 reserves for numbers — now only numeric values use it. Texture is an SVG turbulence stand-in, not a licensed photo |

## D-P2 · Report, ask, routes (H11–H19)

| # | Task | Status | Notes |
|---|---|---|---|
| D6 | Report: camera-first, auto location, client-side compression, consent, status tracking | Working | Real camera capture (`capture="environment"`, mobile opens the camera directly) → `browser-image-compression` (measured ~1s for a 1600×1000 photo) → preview → multipart submit (now sends real `FormData`: kind/lat/lng/text/lang/consent/photo, matching master §8.2 exactly — see contract-notes); geolocation with a graceful fallback to the saved ward's centroid when denied/unavailable; voice-to-text button fills the text field; status progresses received → checked → linked (mocked timing). End-to-end verified: photo upload → consent → submit → "Linked to incident". Duplicate detection not built (stretch, not required) |
| D7 | Ask: voice button + text → `/api/assistant/ask` SSE, streamed answer with citations, read aloud | Working | `useSpeechRecognition` (en-IN/hi-IN/te-IN, feature-detected — graceful no-op where `SpeechRecognition` isn't available, e.g. Playwright's bundled Chromium; real Chrome/Edge have it) fills the question and auto-asks; `speechSynthesis` read-aloud button appears once an answer exists. **Verified in Telugu specifically** (the Phase 2 exit check): a Telugu question gets a streamed Telugu answer with citations, and clicking "read aloud" invokes `speechSynthesis.speak()` with `lang: te-IN`. Voice *input* itself can't be automated-tested — `SpeechRecognition` needs real Chrome with network access to Google's speech service — but it fills the same question field the verified text path uses |
| D10 | i18n completeness script | Working | 113 keys, en/hi/te complete (`npm run test:i18n`) |
| D11 | Hybrid mode against laptop 1 | Partial | `.env.local` configured (`VITE_API_MODE=hybrid`, `127.0.0.1:8000`/`:8001` — A and B run on this same machine here, confirmed with the user, not a separate LAN laptop). Neither port is listening yet (A/B not built/started in this environment), so there's no real data to compare against — but the hybrid machinery itself is verified end-to-end: live calls fail over to mocks transparently, "mock data" badge shows, nothing breaks. Re-run against real data and log mismatches in `docs/contract-notes/D.md` once A/B are up |
| D8 | Routes (stretch) | Not started | |
| D9 | Ward report card (stretch) | Not started | Route + placeholder only, from D-P0 |

Fixed a real bug found during D6 screenshot review: the Ask row (voice button + Ask button) overflowed
horizontally at 360px, clipping "Ask by voice" past the screen edge. Replaced with an icon-only voice
button (consistent with the Report form's own inline mic button) so it can never overflow at any width.

## Bugs found and fixed during D-P1 screenshot review

- **ForecastStrip rendered blank intermittently** (found at 360px during D2 review): `recharts`'
  `ResponsiveContainer` sizes itself from its own internal `ResizeObserver`, which occasionally read
  a stale/wrong box on first paint and never re-measured, leaving the 24h chart permanently blank
  — reproduced in both `npm run dev` and a production `vite preview` build, roughly 1 in 4-6 cold
  loads. Fixed by measuring the wrapper with our own `ResizeObserver` and passing explicit pixel
  `width`/`height` to `<AreaChart>` directly instead of `<ResponsiveContainer>`; confirmed stable
  across 12+ repeated cold loads at 360px after the fix. Worth remembering if any other chart is
  added later: prefer explicit measured dimensions over `ResponsiveContainer` for anything shown
  this early in a page's life.

## Known gaps / follow-ups for D-P1

- `MyAir` chunk still bundles recharts eagerly (~400 KB) — should become its own lazy chunk alongside the forecast chart.
- Landing's LCP has only a ~70-100 ms margin under the throttled-mobile budget (measured 2.40-2.44 s vs the 2.5 s cutoff) — fine today but worth a font-preload pass in Phase 3 before it's re-measured on less friendly hardware.
- Impeccable hasn't been run yet (the Taste skill's own `gate.mjs`/`deal.mjs` pipeline assumes its own static-HTML component kit and doesn't apply to this contract-driven React app; its design checklist was applied manually screen-by-screen instead — each D-P1 row above records that review).
- D1-D5 all have at least one Playwright smoke-test route covered; dedicated `apps/web/e2e` tests per flow (landing, onboarding, My Air, alerts, report, ask) are still D-P3's job, not built yet.
