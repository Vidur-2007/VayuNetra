# Part C · design notes (authority app, ink theme)

One page on how the six authority screens apply master §12, the Linear and Notion notes from awesome-design-md, and the installed Taste and Impeccable skills. Master §12 wins wherever a reference disagrees with it.

## What we take from Linear (UI design, Command Center)

- **A surface ladder instead of shadows.** Linear separates canvas → surface-1 → surface-2 → surface-3 with no drop shadows. We use the same ladder with `--bg #0F1214 → --surface #161A1D → --surface-2 #1D2226`. Cards, drawers and popovers lift by one step. Nothing on ink has a shadow (§12.6).
- **Hairlines only where they carry structure.** Linear uses 1 px hairlines on cards. Master §12.6 allows `--line` only on tables and inputs, so cards have no border. Table rows and inputs get the 1 px line.
- **One accent, used sparingly.** Linear's lavender appears only on the brand mark, focus ring and primary CTA. Our `--accent #6E93FF` follows the same rule: one primary button per screen plus focus rings. AQI colours are the only other colour on the page (60-30-10).
- **Compact controls.** Buttons and inputs use 6 px radius at 36 px on desktop, growing to 44 px on touch screens (§12.10). Labels are 14 px/500.
- **The product UI is the hero.** Linear leads with real product views. The Command Center works the same way: a dense agent graph, a live feed with tool names and latencies, and hypothesis cards, without decorative chrome.
- **Not adopted:** negative display tracking (forbidden by §12.4), eyebrow labels with positive tracking (§12.9) and pill tabs (§12.6).

## What we take from Notion (dashboards: Incident Command, Trust Centre)

- **Database-style rows.** Notion's property tables map onto incident rows: a title, a quiet secondary line, then aligned properties (progress rail, peak value with unit, origin, age). Numbers use Geist Mono with tabular figures, right-aligned.
- **Rectangular 8–10 px geometry, not pills.** Notion buttons are rectangles. Ours are 6 px, cards are 10 px, and only the NAQI chip is a pill.
- **Calm editorial hierarchy.** Notion uses 600-weight headings over 400 body with generous body leading. Our scale: H1 Bricolage 28/34, H2 Geist 20/28, body 15/24, small 13/20.
- **Not adopted:** Notion's pastel card tints, purple CTA and illustration-heavy marketing bands. On these screens AQI colour is the only colour scale (§12.5).

## Screen by screen

| Screen | Layout (§12.8) | How the references apply | Bright moment |
|---|---|---|---|
| City Map | Map at 100 %, KPI strip on top, search top-left, zoom top-right, legend bottom-left, right drawer (C1) | Jakob's-law placement. The basemap is desaturated and darkened so ward NAQI fills are the loudest thing. KPI tiles sit on `--surface` without borders | A new hotspot pulses once (C2), with no looping animation |
| Agent Command Center | Agent graph left, live feed right, hypotheses bottom | Linear density: monospace times, tool names and latencies in a tight grid. A step appears only when its SSE event arrives (`stepReveal`, 240 ms) | The leading-hypothesis card resolves; only it is coloured (Von Restorff) |
| Forecast & Early Warning | Chart with the p10–p90 band, CAMS and persistence dashed, episode card, ward list | Thermal-field texture drawn from the forecast data itself (§12.6). Ranges stated in words ("likely between …") | The threshold-crossing marker |
| Mitigation Studio | Budget on top, editable actions left, scenario chart right | Effects shown as `RangeBar` ranges labelled "assumption". Advanced options sit in a disclosure (Hick's law) | The forecast curve drops when the optimiser runs (the demo's peak) |
| Incident Command | Status board, then a drawer with timeline, assignments and verification | Notion-style rows with a five-step progress rail: detected → investigated → approved → acting → verified (Zeigarnik) | The verified-improvement card (Peak-End) |
| Trust & Model Centre | Data sources · Models · Evaluation · Limitations | Notion tables over a 4 % blueprint grid. Every metric shows its baseline next to it | Model vs CAMS error comparison |

## Rules enforced in code

- **Tokens:** `apps/authority/src/design/tokens.css` holds ink values from §12.5, the AQI band scale, and radii of 6 and 10 px. Fonts are Bricolage Grotesque, Geist, Geist Mono, Noto Devanagari and Noto Telugu. There is no Inter and no negative letter-spacing.
- **Shared components:**
  - `NaqiChip` always pairs the AQI colour with the band name.
  - `OriginBadge` uses a glyph plus a word (● ◐ ◔ ◌ ◇ ⟲), never colour alone.
  - `ProvenanceChip` shows origin · provider · age and opens the full §7.1 record.
  - `RangeBar` shows contributions only as ranges.
- **States:** every data view goes through `QueryView`: skeleton → error with retry → empty → stale banner → success.
- **Motion:** 120–240 ms ease-out. Page transitions are a 280 ms fade with an 8 px rise. Skeletons don't shimmer and there is no bounce or glow. `prefers-reduced-motion` is respected by both CSS and `MotionConfig`.
- **Textures:** the header strip uses 6 % contour lines and the Trust Centre a 4 % blueprint grid. There are no gradients anywhere.
- **Polish:** Impeccable `audit` and `polish` run at the end of each phase. Playwright screenshots at 360, 768 and 1440 px are checked against the §12.9 avoid list.
