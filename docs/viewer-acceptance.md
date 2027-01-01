# Viewer acceptance of a report

What the static viewer (`ui/`) accepts, refuses and shows when it opens a `run.json`. The viewer reads
the engine's report; it never computes a financial figure of its own. It checks that a report is
complete, of a supported version and consistent with the aggregation rules of `contracts/README.md`,
and refuses it otherwise. This file is the viewer's specification for increment F1 (findings G-03,
G-04, G-05, G-06, G-18, G-21 of the G01-P03 frontend audit). The report contract itself
(`contracts/README.md`) is owned by the financial engineering workstream and is not changed here.

## 1. Loading: the most recent intent wins

1. Opening the demo, importing a file and clearing the session are each a new intent. Every intent
   supersedes the ones before it.
2. A response that arrives for a superseded intent (a slow demo fetch, a slow file read) is discarded.
   It never replaces a newer report and never restores a cleared session.
3. Closing the file picker without a file is not an intent: nothing changes.
4. The file input is emptied as soon as the selected file is captured, whether the import is then
   accepted or refused, so the same file can be imported again without clearing the session.

## 2. Atomic state

1. A candidate report is checked completely (sections 3 to 6) before it becomes the active report.
2. A refused candidate changes nothing: the active report, the sidebar, the navigation, the figures and
   the evidence panels stay as they were. The refusal is shown in an element with `role="alert"`,
   in the reader's language, with the reason and its category: **structure** (the report is not the
   shape the engine writes), **financial consistency** (its figures do not agree with each other), or
   **file** (it could not be read or is not JSON). Acceptance is never a statement about where the data
   came from (section 8).
4. A refusal quotes an imported value only clipped: at most 40 characters, JSON-quoted, with control and
   line-separator characters removed. A total the viewer computed from imported amounts is bounded the
   same way. A message never carries an imported or derived value at full length.
5. If drawing an accepted report fails anyway, the previous state is restored and the failure is shown
   the same way.
6. Both kinds of valid report are accepted: `status: "ok"` (findings, summary, KPIs) and
   `status: "blocked"` (no rule was run: no findings, no summary, no KPIs; the anomalies are shown).

## 3. Version

1. Supported `schema_version` values: exactly `"2.0"`. Any other value, including `"2"`, `"2.0.1"`,
   or one with spaces, is refused.
2. A supported version string is necessary, not sufficient: the whole structure of sections 4 to 6
   must also be present.

## 4. Structure

| Field | Accepted |
|---|---|
| `status` | `"ok"` or `"blocked"` |
| `as_of_date` | `YYYY-MM-DD` |
| `data_checks.files_checked`, `files_passed` | integers, `0 ≤ passed ≤ checked`, and `passed = checked −` the number of distinct files named by the anomalies |
| `data_checks.anomalies` | a list of objects with `file` and `expected` text; empty if and only if `status` is `"ok"` (the engine blocks on any anomaly and runs only on none, `engine/schema.py`) |
| `findings` | a list; empty when blocked |
| each finding | `rule_id` one of R1 to R9, `severity` High, Medium or Low, `exposure` one of the six exposures, `currency` EUR, USD or GBP, `entity_id` and `owner` non-empty text, `deal_id`, `account_name`, `account_executive` text or null, `recommended_action` text; material evidence: `evidence.sources` a list of 1 to 100 `{file, key, line ≥ 1}` where `file` is one of the four engine inputs (`crm_deals.csv`, `billing_invoices.csv`, `bank_settlements.csv`, `fx_rates.csv`) and `key` is non-empty, and `evidence.compared` an object with at least one value |
| `summary` (ok) | `findings`, `by_rule`, `by_severity`, `at_risk_eur_by_exposure`, `at_risk_eur_by_rule` |
| `kpis` (ok) | `consolidated_eur` and `by_currency` for EUR, USD and GBP, each with every KPI the viewer shows |

## 5. Money

1. A money value is text with exactly two decimals: `123.45`. Numbers, exponents, separators, missing
   or empty values are refused; nothing is read as zero.
2. Amounts at risk (`amount_at_risk`, `amount_at_risk_reporting_eur`) and the exposure totals are not
   negative (`tests/test_invariants.py` holds the engine to this). KPI amounts may be signed, as the
   contract allows (a gap can be negative).
3. **Legacy zero (documented wire compatibility).** The engine writes `summary.at_risk_eur_by_exposure`
   and `summary.at_risk_eur_by_rule` as `str(sum(..., Decimal(0)))` (`engine/report.py`), so an exposure
   or rule with no finding is written `"0"`, not `"0.00"`. The engine and its output fingerprints are
   not changed; the viewer accepts exactly `"0"` in those two maps, and only when no finding falls in
   that exposure or rule. `"0"` where findings exist is a financial-consistency refusal. Every other
   form (`"0.0"`, `"00"`, `"-0"`, `"0.000"`, `"0,00"`, `"1e2"`, padded text) is a structure refusal.
   KPIs and finding amounts never use the legacy form (`money()` always writes two decimals).
   An accepted `"0"` (or absent key) is displayed as `0.00 EUR` in English and `0,00 EUR` in French;
   the report itself is not rewritten.
4. `net_collection_rate_pct` is text with two decimals, or null when nothing is due.
5. Amounts are compared and sorted as exact integer cents, never as binary floating point.

## 6. Consistency with the documented aggregation rules

The contract states that consolidated at-risk totals are the sum of the findings' own EUR amounts, and
that each exposure is totalled separately, "so money owed to the company is never added to money it
owes". The viewer checks, to the cent:

1. `summary.findings` equals the number of findings; `by_rule` and `by_severity` equal the counts.
2. `at_risk_eur_by_exposure[e]` equals the sum of `amount_at_risk_reporting_eur` over findings of
   exposure `e`, for each of the six exposures. A key may be absent only if no finding has that
   exposure; a populated category needs its key, even when its findings total `0.00`.
3. `at_risk_eur_by_rule[r]` equals the same sum over findings of rule `r`, with the same rule for an
   absent key.
4. Each consolidated exposure KPI equals its exposure total (`revenue_leakage_at_risk`,
   `customer_liability_at_risk`, `to_verify_amount`, `collections_at_risk`, `unapplied_cash_amount`,
   `billing_integrity_at_risk`).

A report that fails any check is refused (section 2). The viewer shows no figure that adds different
exposures together: the overview leads with revenue leakage, and the share shown for each exposure is
its share of the findings (a count), not of a combined amount, labelled "Share of findings" ("Part des
constats"). Unused exposure and rule categories stay visible at zero.

## 7. Resource limits

Checked before anything is parsed or drawn:

| Limit | Value | Why |
|---|---|---|
| Report file size | 16 MiB | The demo report is about 52 KB; the engine's own inputs stop at 50 MB |
| Findings | 10,000 | The register draws one row per finding |
| Anomalies | 10,000 | The blocked view draws one row per anomaly |
| Evidence sources per finding | 100 | The demo uses at most 4 |

A file over the size limit is refused from its size alone, without being read. These are **viewer**
limits, provisionally approved; they are not a statement of the engine's capacity.

Measured cost at the limits (headless Chromium 158, two-core cloud container; `tests_browser`):

| Case | Size | Validate and draw the overview | Draw the register |
|---|---|---|---|
| 10,000 findings | 8.5 MiB | 0.16 s | 1.17 s |
| 10,000 findings, padded text | 15.85 MiB | 0.34 s | 1.55 s |
| Blocked report, 10,000 anomalies | — | 0.74 s | — |

The tests assert an upper bound of 15 s per step, to catch a change of order, not to promise a time.

## 8. Identification and authenticity

Increment F2 (findings G-01, G-02). The viewer says what the report on screen is from **how it was
loaded**, never from a field of the report.

1. **Two identifications, one per loading path.** The permanent banner at the foot of every view starts
   with the identification of the active report, then the engine statement
   ("Deterministic Rule Engine · Amount at risk = unverified exposure requiring human review."):

   | Loading path | English | French |
   |---|---|---|
   | *Open demo*, or the demo opened on arrival (`sample_run.json` fetched from the viewer's own origin) | Synthetic demonstration data | Données de démonstration fictives |
   | *Load run.json* (a file chosen by the reader) | Local report — source authenticity not independently verified | Rapport local — authenticité de la source non vérifiée indépendamment |
   | No active report (before the demo arrives, after *Clear session*, or when the demo cannot be read) | no identification: the banner carries the engine statement only | idem |

2. **Nothing in the report can change it.** The report's `banner` field, its fingerprints, its
   `tool` or `engine_version`, and the fact that it is byte-identical to the demo do not make a local
   report "demonstration data", and are never displayed as an identification. Structural validity and
   financial consistency (sections 3 to 6) show that a report is whole and agrees with itself; neither
   shows that it came from the engine, nor from real or synthetic data.
3. **The identification moves only with the active report.** An accepted import or demo sets it; a
   refusal (section 2) leaves it as it was; a draw that fails restores it with the previous report
   (section 2.5); *Clear session* removes it; a reload starts again from the demo, since a local report
   lives in memory only. A language switch translates it and never changes it.
4. The sidebar badge and the page-head tag follow the same loading path ("Demo · Synthetic data",
   "Local file · in memory only").
5. **Translations.** No key of the translation tables may be defined twice: a duplicate key is legal in
   JavaScript and silently replaces the first value (G-01: the French "Known limits" card title showed
   "[object Object]"). `tests/test_ui.py::test_no_duplicate_key_in_the_translation_tables` checks every
   object literal of the tables.

## 9. Browser tests

`tests_browser/` runs these rules in Chromium against the viewer served with the headers of
`ui/vercel.json`. `test_engine_compat.py` uses reports written by the engine CLI itself
(`tests_browser/engine_reports.py`: zero findings, one exposure, signed KPIs, blocked). The suite sits
outside `tests/`. The read-only CI job **viewer (Chromium + axe-core)** runs `make browser` separately
from `make verify`. It requires 186 distinct passing browser cases (11 of them for the installed application) and six accessibility runs across
both languages and three widths. Skips, incomplete collection and a missing browser fail the job.
A local developer can still run one browser test with pytest. The minimum applies only to the full job.
The count is a floor, not proof that every individual case is still present.

For CPython 3.12 on Linux x86-64 or macOS arm64, in a clean environment with Node and npm available,

```sh
python -m pip install --require-hashes --only-binary=:all: -r requirements-browser.txt
npm ci --prefix tests_browser --ignore-scripts --no-audit --no-fund
python -m playwright install --only-shell chromium
make browser PYTHON=python
```

On a clean Linux runner the workflow also installs system libraries with `--with-deps`.
Axe-core runs in the test browser only. Violations in the configured WCAG and best-practice rules fail
the job. Incomplete checks still require review. The CI/CD and front-end changes add no runtime assets.
Making this job a required status check on a protected branch is a separate repository setting.

## 10. Keyboard and accessibility

Increment F3 (findings G-07 to G-11). These rules change behaviour and markup only; the look of every
view is unchanged (`docs/design-system.md`).

1. **Focus survives a redraw (G-07).** A control that redraws the page (a filter, the filter button,
   a finding in the list, the search box) keeps the keyboard focus: after the redraw, focus returns to
   the control with the same stable key (`data-fk`). A redraw never moves focus when nothing in the
   page held it. Changing view still moves focus to the main region, on purpose.
2. **Arrows belong to the list (G-08).** ↑ ↓ Home End move through the findings only while focus is on
   an option of the list. Anywhere else they keep their default effect (scrolling the page).
3. **The findings list is an ARIA listbox (G-09).** One tab stop: the selected option has
   `tabindex="0"`, every other `-1`. `aria-selected` is `true` on exactly one option and `false` on the
   others; `aria-current` is not used. ↑ ↓ move to the previous or next option, Home and End to the
   first and last; selection follows focus, and moving past either end stays there.
4. **Rows are operated through a button (G-10).** A table row that opens a finding has no tab stop of its
   own; its first cell holds a `<button type="button">`, reached by Tab and activated by Enter or Space.
   A click anywhere on the row still opens it.
5. **Landmarks and names (G-11).** The permanent banner is in a `<footer>` (content information); every
   column header has text; a table wrapper that scrolls sideways at the current width is a region
   (`role="region"`, `tabindex="0"`, named after its card), and one that does not scroll has no tab stop.
   This is re-evaluated after every redraw and on resize.
6. **What these checks do not establish.** They cover the rules found by axe-core 4 and the scripted
   keyboard checks of the audit. No screen reader was used; WCAG 2.2 AA conformance is not claimed.

## 11. Small screens and empty reports

Viewer evaluation, front end and browser checks. The report schema, calculation rules and storage are unchanged.

- In both languages, all views fit at 320, 390 and 1440 CSS pixels. Only designated regions such as
  tables may scroll sideways. Both language choices must stay within the frame.
- The link to the parent control or exposure list stays fully visible, operable and at least 24 by
  24 CSS pixels. It must never be clipped by the breadcrumb or covered by the review button.
- The Audit limits table names the identifier and description columns. A card containing subheadings
  must introduce them with a heading at the preceding level.
- A valid report without findings explains the outcome on the overview and register. The overview
  does not offer a largest finding or draw an empty ranking. A blocked run still shows its anomalies.
- Refreshing a cleared session loads the synthetic demo again. No imported file is persisted.

## 12. Local evidence checks

Viewer evaluation, front end and data handling. These checks operate in memory only.

1. Each local checksum selection belongs to the active report. A later selection supersedes it.
   A delayed read cannot attach a checksum to a replacement report or revive a cleared session.
2. The same rule applies to a source CSV, including while its SHA-256 is being computed.
   Clear the earlier result as soon as another file is selected. Display the row only after
   verifying the file against the active report and matching the cited line and key.
3. A failed read leaves an explicit message in the current language. The previous match and
   source row are no longer current. A reader can retry without reopening the report.
4. A match shows agreement with the supplied reference. It establishes neither provenance
   nor completeness. A checksum supplied alongside a file may have the same author.
5. While a local report is active, the viewer writes only the overview and language to the URL
   fragment. The local source key, selected finding and filters stay out of browser history.
   Refresh returns to the synthetic overview in the reader's language. Demo links still open
   their named views. A route must be an own entry of the view registry.

## 13. Queue counter contrast

Viewer evaluation, front end and CI. Single digits can be marked inconclusive by axe-core.
Check the effective foreground against the button or group background in the rendered queue
for every segment. Require a contrast ratio of at least 4.5 to 1 for the small counters.

## 14. Plain screens first

Viewer, front end. The daily reader is an accountant; the auditor needs the same screen to go deeper.

1. Fingerprints, contract names, policy keys and specification references sit under "Technical details", folded on
   arrival and operable from the keyboard. The verdict they support ("Matches", "Does not match") is never folded.
2. Rule texts say a policy key in words. The key itself is in the technical details.
3. A long list is counted in full and drawn a page at a time. "Show more" grows it, and End reaches the last finding.
   A hidden row is never left out of a count or a total.
