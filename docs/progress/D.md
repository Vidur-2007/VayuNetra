# Part D — Citizen + Landing — Progress

Legend: **Working** · **Partial** · **Mocked** · **Not built**. Checked in the running app (`npm run dev` in `apps/web`, mock mode unless noted).

## D-P0 · Toolkit and own scaffold (H0–H2)

| # | Task | Status | Notes |
|---|---|---|---|
| D0.1 | UI toolkit install + design notes | Working | `~/.claude/skills/{design-taste-frontend,impeccable,motionsites-web-builder,reanimate}`; `docs/progress/D-design-notes.md` written (Apple/Stripe read; no Duolingo design.md exists in awesome-design-md, used master spec instead) |
| D0.2 | `apps/web` scaffold (Vite+React19+TS strict+Tailwind4+Motion+Lenis+TanStack Query+react-router+i18next+Leaflet+Recharts+three+R3F+drei+vite-plugin-pwa+html-to-image); fonts; tokens.css | Working | `npm run build` and `npm run dev` both green. Lenis and Leaflet are installed but not yet wired into a screen (no scroll story or map built yet — that's D1/D-P1) |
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
| D5 | Landing | Partial | Five sections, R3F point cloud (colour-by-NAQI, wind-driven drift), portal cards, footer all built; LCP not yet measured on a throttled profile; texture is an SVG turbulence stand-in, not a licensed photo |

## D-P2 / D-P3

Not started. D6 report flow has a working skeleton (submit → received → checked → linked, mocked) built ahead of schedule while D0.3/D0.4 were in progress, but photo capture/compression, duplicate detection and the full voice pipeline are **Not built**. D7 ask has a working mock SSE round-trip in English/Hindi/Telugu text but no Web Speech voice input/output yet. D8–D11 not started.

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

- Lenis smooth scroll not yet wired to the landing.
- `MyAir` chunk bundles recharts eagerly (403 KB) — should become its own lazy chunk alongside the forecast chart.
- No real "still image" asset for the hero's reduced-motion/no-WebGL fallback yet (an empty div today) — needs an actual rendered frame once the cloud's look is finalized.
- Taste skill / Impeccable polish passes have not been run against any screen yet; screenshots at 360/768/1440 not taken.
