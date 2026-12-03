# Design system

The rules every screen of the platform follows. They were drawn from a set of reference dashboards chosen by
the author (a care-coordination dashboard, a CRM workspace, a banking overview, a patient record, an LMS
walkthrough video and a teacher dashboard). The references are not stored here: they belong to their designers.
What is kept is the rule each one teaches, written for a finance control tool.

`ui/styles.css` implements these tokens. A change of look starts here, then the stylesheet, then the tests.

## 1. Principles

1. **A work tool, not a showcase.** A billing or finance team must be able to use it all day: light surfaces,
   dense but calm tables, one saturated card per screen at most.
2. **Real data only.** No sparkline, trend arrow or delta without the history behind it. A chart that has
   nothing true to draw is not drawn.
3. **Numbers first.** The figure is the largest thing in its card; its label is small and quiet. Cents are
   lighter than units. Amounts in columns use a face with tabular figures.
4. **Round and soft.** Large radii, pills and circles; borders are 1 px and light; shadows are barely there.
5. **Motion explains.** Things build in once, in order; figures count to their exact value; anything that
   moves afterwards answers an action. Everything stops when the reader asks for reduced motion.
6. **Owners are functions, not faces.** No photos or avatars of people; the references use them, the platform
   does not (see `ETHICS.md`).

## 2. Tokens

### Colour

| Token | Value | Use |
|---|---|---|
| `--backdrop` | `#E5E5E5` | Around the window |
| `--canvas` | `#F2F2F1` | Window background |
| `--sheet` | `#FFFFFF` | Cards, tables, drawer |
| `--line` | `#E1E1E0` | 1 px borders, dividers, empty dots |
| `--muted` | `#9D9D9D` → `#6B6B6B` for text | Labels (text uses the darker step for contrast) |
| `--ink` | `#000000` / `#16181D` | Text, primary buttons, active pill |
| `--graphite` | `#333333` | The dark side card |
| `--blue` | `#076CFC` | Brand accent: links, focus, the hero card |
| `--focus` | `#C8F169` | The one item in focus (selected work item, live step) |
| Severity | red `#D23F33`, amber `#B8700A`, green `#23845E` | Pills, dots, ticket icons; each with a 10 % tint |
| Exposure hues | blue, orange `#F26B1D`, violet `#7B5CF0`, teal `#14A38B`, red `#E0483E`, amber `#E8A33A` | Dot histograms and filters, one hue per exposure |

Text contrast is WCAG AA at least: `#9D9D9D` is for dots and borders, never for body text.

### Type

- **Urbanist** (SIL OFL, self-hosted) for everything that is words. Lufga, used by one reference, is a paid
  face; Urbanist is the open alternative with the same geometric, round character.
- **System UI** (`system-ui`, SF Pro, Segoe UI) for amounts in columns, because Urbanist has no tabular figures.
- Headings are **large and light**: page title 48–64 px, weight 500, tracking −0.03 em. Card titles 18–20 px,
  weight 600. Labels 13 px, weight 500. Big figures 40–64 px, weight 500.
- Sentence case everywhere. No all-caps labels.

### Shape and space

- Radii: window 34 px, card 28 px, inner block 18 px, control 999 px (pills), icon button 50 %.
- Spacing on a 4 px grid; cards 22–24 px inside, 16 px between cards.
- Shadows: `0 1px 2px` at 4 % plus `0 8px 24px` at 5 %; the hero alone casts a coloured shadow.

## 3. Components

| Component | Rule | Source |
|---|---|---|
| Window | The app sits in one rounded window on a grey backdrop | Care dashboard, patient record |
| Pill navigation | Views in a white pill bar; the active one is a black pill | Banking, patient record |
| Notched card | A card can lose a corner to host a round action button (open, notify, export) | CRM workspace |
| Round icon button | 44–56 px circle, 1 px border; black when it is the main action | CRM workspace |
| Pill filters | "All" is white and filled; others are outlined; the count sits beside the title, underlined | CRM workspace |
| Metric row | One card, columns split by 1 px rules: label, big figure, a dot histogram of the real items | Care dashboard |
| Hero card | One saturated card per screen: total, chips, dense bars (one bar per real item), tooltip on hover | Banking |
| Dark card | Graphite card for one ratio, drawn as a ring | LMS video |
| Ribbons | Flow from a source block to what passed and what stopped, pastel ribbons, percentages on the left | LMS video |
| Status pill | Outlined, tinted, with a dot; text says the state, never only the colour | Care dashboard |
| Segmented progress | Steps as short bars (3 of 6) | Care dashboard |
| Level dots | Five dots from red to green for a graded level | CRM workspace |
| Work list | Icon tile, name, one-line context, amount on the right | Care dashboard activity |
| Node-link chain | Evidence as nodes on a rail: CRM, then billing, then bank, each with its file and line | Patient record |
| Drawer | Floating rounded panel on the right, slides in | Patient record |

## 4. Motion

| When | What | Duration |
|---|---|---|
| A view opens | Cards rise 18 px and fade in, one after another | 700 ms, 90 ms apart |
| A figure appears | Counts from 0 to its exact value, then is replaced by the exact text | 1 200 ms |
| A chart appears | Bars grow from the baseline, the ring draws, ribbons draw left to right, dots pop | 0.9–1.4 s, staggered |
| The pointer is over the hero | It tilts up to 4° toward the pointer; its layers drift at two depths (parallax) | 500 ms ease |
| The page scrolls | The hero's chart layer drifts slower than the page | follows scroll |
| A hover | Buttons lift 1 px; tickets lift 3 px; round buttons turn 12° | 200–250 ms |
| `prefers-reduced-motion` | Nothing moves; every value is shown final at once | — |

Easing: `cubic-bezier(.2, .8, .2, 1)`. Styles are set through the CSSOM only, which the page's
Content-Security-Policy allows; no inline `style` attribute is ever written.

## 5. What is not copied

- People: avatars, photos, greetings by name.
- Decorative 3D objects and mock devices: they belong to the presentation shot, not to the product.
- Trends and deltas the data cannot support.
- The references' brand marks, copy and layouts screen for screen.

## 6. Checks

- `tests/test_ui.py` keeps the CSP, the self-hosted font and its licence, tabular figures for amounts, French
  for every string, and a node kind for every evidence file.
- Every change is looked at in Chromium at 1440, 1100 and 390 px, in English and French, with no console error
  and no horizontal scroll, before it is proposed.
