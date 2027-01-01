# Navigation map

How the reader moves through the viewer, and how every population opened from a headline returns to it
(`USER_JOURNEY.md` §6). Built screens only; class 3 and 4 screens of `screen-map.md` have no entry.

Addresses below describe synthetic demo links. When a local report is active the viewer
keeps only the overview and language in the fragment. Local identifiers and filters stay
in memory. A page refresh returns to the synthetic demo. See viewer acceptance §12.

## 1. Menu

| Group | Screen | Address | Inventory |
|---|---|---|---|
| Monitor | Overview | `#/overview` | UI-06, UI-17 |
| Monitor | Exposure | `#/exposure`, `#/exposure/<exposure>` | UI-22, UI-23 |
| Monitor | Exceptions register | `#/exceptions?rule=&exposure=&severity=&currency=&owner=&sel=&from=` | UI-24, UI-25, UI-29 |
| Monitor | Billing support queue | `#/queue` | (part of UI-32, read-only) |
| Controls | Control library | `#/controls`, `#/controls/<rule>` | UI-19, UI-20 |
| Controls | Data sources and quality | `#/data`, `#/data?file=<file>` | UI-08, UI-13, UI-14 |
| Proof | Identification and integrity | `#/integrity` | UI-31, UI-68 |
| Proof | Report preview | `#/report` | UI-37 |
| (detail) | Source record | `#/source/<file>?line=<n>&key=<k>&from=<view>` | UI-30 |
| (detail) | Validation anomaly | `#/data/a<n>` | UI-50 |
| (detail) | Benchmark method | `#/benchmark/method` | UI-82 |
| Proof | Audit and governance | `#/audit` | UI-38 (one run) |
| Proof | Benchmark | `#/benchmark` | preserved |

The order of the menu is the order of the journey: see what is at stake, work it, understand the controls and the
data behind it, then prove it. Page changes slide the way the menu is laid out (design system §4).

## 2. Addresses

- Every screen and every selection that matters has an address in the URL fragment: a screen can be bookmarked,
  reloaded, and the browser's Back and Forward buttons walk the reader's own path.
- The fragment never leaves the browser (it is not sent to the server) and holds only screen names, rule and
  exposure keys, filter values and the selected finding's identifier (`entity_id` + `rule_id`). No amount, account
  name or person.
- `?lang=fr` stays in the query, as before.
- An address the report cannot satisfy falls back without error: an unknown control opens the library, an unknown
  exposure the exposure list, and a filter naming nothing in the report is dropped.
- Moving to a screen adds a history entry; changing a filter or the selected finding replaces it.

## 3. Transitions

| From | Action | To | Return |
|---|---|---|---|
| Overview, attention panel | Open finding | Register, that finding | Back |
| Overview, figures row | Review the largest / Open the register / Work the queue | Register / register / queue | Back |
| Overview, exposure card | A row | Register filtered by exposure | Back |
| Overview, exposure card | View all | Exposure | Back |
| Exposure | A row | Exposure detail | Breadcrumb, "Exposure" button, Back |
| Exposure detail | Open the n findings | Register filtered by exposure, `from=exposure/<e>` | "Back to <exposure>", Back |
| Exposure detail | A rule row | Register filtered by exposure and rule | Same |
| Exposure detail | A finding | Register, that finding | Same |
| Control library | A row (click or Enter) | Control detail | Breadcrumb, "Control library" button, Back |
| Control detail | Open the n findings | Register filtered by rule, `from=controls/<rule>` | "Back to R<n> · <name>", Back |
| Control detail | An exposure pill | Exposure detail | Back |
| Control detail | An input file pill | Data, filtered to that file | Back |
| Register, finding | R<n> · Control library | Control detail | Back |
| Register, finding | <exposure> · Exposure | Exposure detail | Back |
| Register, finding | Identification and integrity | Identification and integrity | Back |
| Data | A file with anomalies | Data, errors filtered to that file | Back |
| Integrity | Audit and governance / Data sources and quality | Those screens | Back |

The menu always clears the origin: "Back to" appears only when the register was opened from a headline.

## 4. Keyboard

- Every row that opens something is focusable and opens with Enter.
- In the register, ↑ and ↓ move through the list from anywhere but a text field or a menu.
- Focus moves to the main region on every screen change; Tab order follows the reading order.
