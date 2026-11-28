# Part D — Design notes (toolkit + references)

Toolkit installed (user-level, `~/.claude/skills/`, so `apps/web/` stays the only tracked product folder):
- `design-taste-frontend` (Taste skill) — design judgement while building each screen.
- `impeccable` — polish pass at the end of each phase; also audit/critique commands.
- `motionsites-web-builder` (MotionSites) — landing scroll-story construction.
- `reanimate` — frame-accurate recreation of a specific reference animation, if needed for the 3D point cloud or orb.
- `@playwright/cli` — used ad hoc via `npx @playwright/cli` for 360/768/1440 screenshots on chromium/msedge; project Playwright config itself lives in `apps/web` (D0.6).

Read from `awesome-design-md`: Apple and Stripe design.md files exist in that repo; **Duolingo is not present** in the repo's list (checked `design-md/`: no `duolingo` folder). Duolingo guidance below is therefore taken from the master spec's own §12.2/§12.3 references plus general knowledge of its onboarding pattern, not a scraped design.md.

## What we take from each, and where master spec overrides it

### Apple — landing motion, page transitions
Take: photography/subject-first restraint (for us the subject is the live 3D ward-NAQI point cloud, not product photos); one quiet accent color driving every interactive element; alternating full-bleed sections as the section divider instead of borders; a single soft shadow reserved for the one "lifted" element per view (for us: the floating forecast/legend panel), never on buttons or cards; `transform: scale(0.95)` as the universal press micro-interaction; backdrop-blur only on sticky/floating bars.
**Override:** Apple's signature negative letter-spacing and SF Pro are explicitly banned by master §12.4 ("no negative letter-spacing"). We keep Apple's *restraint and pacing*, not its type tracking. Use Bricolage Grotesque / Geist as specified, tracking 0.

### Stripe — landing section pacing
Take: one claim per section, generous section padding (64–96px rhythm), a composited "product UI" proof next to each claim (for us: a live stat — city NAQI, hotspot count, episode probability — instead of a dashboard screenshot), tight pill buttons as the only filled-button shape, pricing-style card rhythm reused for the five landing sections (What·Where·Why·Next·Do).
**Override:** Stripe's gradient-mesh backdrop is explicitly banned by master §12.6 ("textured backgrounds, never gradients") and §12.9 ("gradient backgrounds"). Our hero uses a desaturated cloudy-sky photo + the R3F point cloud instead of a gradient mesh. No gradient text anywhere.

### Duolingo — onboarding (from master spec, not a scraped file)
One question per screen, large single choice targets, immediate visual confirmation of a choice, a single forward action, no back-tracking friction. Applied to D1 onboarding: location → language → alerts opt-in, one per screen, choices persisted to localStorage.

## Tokens carried forward (master §12.4–12.6, paper theme — not re-derived from Apple/Stripe hexes)
`--bg #F5F3EE · --surface #FFFFFF · --surface-2 #ECE9E2 · --line #DDD8CE · --text #16191B · --text-2 #5D666B · --accent #2F5BD9 · --ai #3F4FA8`. NAQI band fills/text per §12.5 table, used only for data, always with the band name next to the colour. Display/H1 = Bricolage Grotesque Variable 600; H2/Body/Small = Geist Variable; Numbers = Geist Mono `tabular-nums`. Radius 6 (inputs/chips), 10 (cards/drawers), pill reserved for the NAQI chip only. 4-point spacing grid (4/8/12/16/24/32/48/64), matching the Apple/Stripe 8px-base instinct but snapped to master's own scale, not theirs.

## Master §12.9 avoid-list — explicit watch items for D
No purple/gradient backgrounds, no gradient text, no glow, no glossy blobs, no emoji in nav, no pill badges everywhere (pill is NAQI-chip-only), no eyebrow labels, no ALL-CAPS subtitles, no negative kerning, no Instrument Serif/Inter, no icon-in-a-box feature cards, no generic stat banners, no centring everything, no squircles, no bordered containers everywhere, no section numbering, no periods in titles.
