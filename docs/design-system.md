# Design system

The viewer uses the visual grammar of **CIO Control** (`mae2014/cio-portfolio-briefing-agent`, `frontend/`), the
author's portfolio decision tool, so that her products read as one family. This file records that grammar as it
applies here. `ui/styles.css` implements it; a change of look starts here, then the stylesheet, then the tests.

## 1. Principles

1. **A work tool, not a showcase.** Light studio canvas, rounded surfaces, black pills, very large light titles and
   figures, hairlines. Colour appears only where a state demands it.
2. **One accent surface per screen.** `--accent` (ultramarine) is reserved for the one panel that requires attention:
   on the overview, the sentence that says what needs human review and the largest items. `--signal` (lime) marks it,
   under dark or on accent only.
3. **Real data only.** No sparkline, trend or delta without the history behind it. Shares are computed from exact
   cents. Every row, tick and bar is a real finding or a figure from `run.json`.
4. **Text is true at every frame.** No figure counts up, nothing follows the pointer, nothing is driven frame by frame.
5. **Owners are functions, not faces.** No photos, avatars or greetings by name (see `ETHICS.md`).

## 2. Tokens

### Colour

| Token | Value | Use |
|---|---|---|
| `--canvas` | `#e6e6e5` | Page background, sidebar, top bar |
| `--surface` | `#f6f6f5` | Cards |
| `--raised` | `#ffffff` | Sidebar run card, selected list item, tiles, light pills |
| `--ink` | `#0a0a0a` | Text, primary pill, active navigation pill, passed share in a bar |
| `--ink-3` | `#545454` | Secondary text (6.0:1 on canvas) |
| `--line`, `--line-2` | 9 % and 18 % ink | Hairlines and pill borders |
| `--accent` | `#2313e6` | The one attention panel and the attention pill in the top bar |
| `--signal` | `#e2ff3b` | The square mark of the attention panel |
| `--crit` | `#b3261e` | High severity, amounts at risk, what stopped in a flow |
| `--warn` | `#7d4f00` | Medium severity, demo data, "To do" |
| `--ok` | `#1b6238` | Passed checks, "Done" |
| `--info` | `#2a24a8` | Recommended actions, local file |

States use a tag: a soft fill, a small square mark and a word. Never colour alone.

### Type

- **Urbanist** (light, 300 to 400) for titles and large figures: page title 44 to 72 px, tracking −0.045 em; card
  titles 21 px; attention sentence 26 to 36 px.
- **Geist** for everything that is read: 13.5 px body.
- **Geist Mono** for amounts, identifiers and fingerprints in columns (tabular figures).
- The three faces are self-hosted under the SIL Open Font License 1.1 (`ui/fonts/*-OFL.txt`); they are the files
  CIO Control ships, byte for byte (SHA-256 in its `frontend/fonts/README.md`).
- Sentence case everywhere. No all-caps labels.

### Shape

Cards 28 px radius, no border; pills 20 px (40 px tall), small pills 17 px; list items and tiles 20 px; tags 13 px;
navigation items 21 px. Shadows: none, except the tooltip.

## 3. Components

| Component | Rule |
|---|---|
| Sidebar | On the canvas: product name in Urbanist, a white card for the control in view (date and source), grouped navigation in the order of the journey (Monitor, Controls, Proof) with the active page as a black pill and the register's count, file actions at the foot; it scrolls on its own when the window is short |
| Top bar | Breadcrumb on the left (group / screen / item, the screen a link back to its list when an item is open); the attention pill (accent, signal mark) when findings exist; the language switch. At 650 px and below the breadcrumb gets its own row and the parent button stays fully visible |
| Page head | Meta line (source tag, date, data-checks tag); title in light Urbanist; one sentence; actions on the right, the main one black, wrapping under the title on a narrow screen. When the register was opened from a headline, a ghost "Back to …" pill comes first |
| Attention panel | Accent surface: a sentence built from the run (total, findings, share of leakage, high severity) and the four largest items, each with an "Open finding" pill |
| Figures row | Three figures separated by hairlines, each with a "To do" link |
| Card | Surface, title, one-line subtitle, optional light pill ("View all") |
| Tick scale | One tick per 5 % of the total, the share in ink |
| Flow bar | What passed in ink, what stopped hatched in `--crit`, with exact amounts below |
| Closing pills | "Done" or "To do" rows that open in place (data checks, known limits) |
| Register | Two panes: searchable, filterable list on the left (↑ ↓ to move); the finding on the right with three tiles (amount, EUR, entity), next step, evidence rows (`file:line`) and values compared; under the next step, small pills to the finding's control, exposure and the integrity check |
| Definition list | A specification shown as label and text in two columns (one column under 900 px): the control's trigger, amount basis and severity, in the contract's words |
| Tiles row | Three surface tiles above a detail screen: the engine's figure in Urbanist (`--crit` when there is exposure), a count with its severity tags, and a definition |
| Status tag | A control's state in this run: "Findings n" (filled, `--crit`), "No finding" (`--ok`), "Not run" (`--warn`, a blocked report). Never "No finding" for a control that did not run |
| Fingerprint pair | Two SHA-256 values in Geist Mono, "Computed here" above "Expected", then a tag: "Matches" (`--ok`), "Does not match" (`--crit`), "Not computed" (`--warn`) |
| Link pills | Small outline pills that open a related screen (an exposure, an input file); a file name in Geist Mono |

### Batch 3 additions

- **Loading line** (`#loading`): a quiet surface strip with `role="status"` above the page, outside `#main`. It
  announces a load without redrawing the report on screen.
- **Labelled lists** (`.plain.limits` with `.lim-h`): each list names its source (this report, the specification).
- **Print**: `@media print` hides the sidebar, top bar, page actions, alerts and footer; cards print flat on white.
- **Row content** (`.row-content`): a definition list of header → value, shown only from a verified copy.

## 4. Motion

One sequence on arrival, then movement only answers a gesture.

| When | What | Duration |
|---|---|---|
| The demo or a file opens | Panels rise 14 px and fade in, 80 ms apart; ticks rise; flow bars extend | 0.5 to 0.9 s |
| The page changes | The page slides 10 px the way the menu is laid out (down the menu enters from below) | 300 ms |
| A press | Buttons and navigation scale to 0.97 | 160 ms |
| `prefers-reduced-motion` | Nothing moves | none |

Easing `cubic-bezier(.23, 1, .32, 1)`. No figure animates, no element follows the pointer. Styles are set through the
CSSOM or classes, so the Content-Security-Policy (`style-src 'self'`) holds.

## 5. Checks

`tests/test_ui.py` keeps the CSP, the self-hosted fonts and their licences, the mono face for amounts, figures that
never animate, French for every string, a source label for every evidence file, and the core tokens of this file in
the stylesheet, every menu entry drawing a screen, and the control library's owners, exposures and thresholds equal to
the engine's and the contract's. `tests_browser/` checks every screen in Chromium at 1440, 390 and 320 px, in English and
French, with no page error and no horizontal scroll, and the routes and returns of `docs/frontend/navigation-map.md`.
Each change is also looked at by eye at all three widths.

## 6. Screens

The screen inventory, its classes and what each screen needs are in `docs/frontend/screen-map.md`. The one accent
surface stays the attention panel of the overview; the screens added in 2026-12 use none. A screen that would need a
service the product does not have is not drawn, not even disabled.
