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
4. The file input is reset after each import, so the same file can be imported again.

## 2. Atomic state

1. A candidate report is checked completely (sections 3 to 6) before it becomes the active report.
2. A refused candidate changes nothing: the active report, the sidebar, the navigation, the figures and
   the evidence panels stay as they were. The refusal is shown in an element with `role="alert"`,
   in the reader's language, with the reason.
3. If drawing an accepted report fails anyway, the previous state is restored and the failure is shown
   the same way.
4. Both kinds of valid report are accepted: `status: "ok"` (findings, summary, KPIs) and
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
| `data_checks.files_checked`, `files_passed` | integers, `0 ≤ passed ≤ checked` |
| `data_checks.anomalies` | a list of objects with `file` and `expected` text |
| `findings` | a list; empty when blocked |
| each finding | `rule_id` one of R1 to R9, `severity` High, Medium or Low, `exposure` one of the six exposures, `currency` EUR, USD or GBP, `entity_id` and `owner` non-empty text, `deal_id`, `account_name`, `account_executive` text or null, `recommended_action` text, `evidence.sources` a list of `{file, key, line ≥ 1}`, `evidence.compared` an object |
| `summary` (ok) | `findings`, `by_rule`, `by_severity`, `at_risk_eur_by_exposure`, `at_risk_eur_by_rule` |
| `kpis` (ok) | `consolidated_eur` and `by_currency` for EUR, USD and GBP, each with every KPI the viewer shows |

## 5. Money

1. A money value is text with exactly two decimals: `123.45`. Numbers, exponents, separators, missing
   or empty values are refused; nothing is read as zero.
2. Amounts at risk (`amount_at_risk`, `amount_at_risk_reporting_eur`) and the exposure totals are not
   negative (`tests/test_invariants.py` holds the engine to this). KPI amounts may be signed, as the
   contract allows (a gap can be negative).
3. `net_collection_rate_pct` is text with two decimals, or null when nothing is due.
4. Amounts are compared and sorted as exact integer cents, never as binary floating point.

## 6. Consistency with the documented aggregation rules

The contract states that consolidated at-risk totals are the sum of the findings' own EUR amounts, and
that each exposure is totalled separately, "so money owed to the company is never added to money it
owes". The viewer checks, to the cent:

1. `summary.findings` equals the number of findings; `by_rule` and `by_severity` equal the counts.
2. `at_risk_eur_by_exposure[e]` equals the sum of `amount_at_risk_reporting_eur` over findings of
   exposure `e`, for each of the six exposures (a missing key counts as zero findings only if no
   finding has that exposure).
3. `at_risk_eur_by_rule[r]` equals the same sum over findings of rule `r`.
4. Each consolidated exposure KPI equals its exposure total (`revenue_leakage_at_risk`,
   `customer_liability_at_risk`, `to_verify_amount`, `collections_at_risk`, `unapplied_cash_amount`,
   `billing_integrity_at_risk`).

A report that fails any check is refused (section 2). The viewer shows no figure that adds different
exposures together: the overview leads with revenue leakage, and the share shown for each exposure is
its share of the findings (a count), not of a combined amount.

## 7. Resource limits

Checked before anything is parsed or drawn:

| Limit | Value | Why |
|---|---|---|
| Report file size | 16 MiB | The demo report is about 52 KB; the engine's own inputs stop at 50 MB |
| Findings | 10,000 | The register draws one row per finding |
| Anomalies | 10,000 | The blocked view draws one row per anomaly |
| Evidence sources per finding | 100 | The demo uses at most 4 |

A file over the size limit is refused from its size alone, without being read.

## 8. Identification and authenticity

Out of scope for F1 (increment F2): the viewer does not treat any field of an imported report, its
`banner` included, as proof of where its data comes from.
