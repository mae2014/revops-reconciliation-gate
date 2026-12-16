# Atlas reconciliation (P0)

Input: `G01-P03-Gate-UI-Atlas` (16/12/2026): 82 views and 12 states, desktop 1440 and mobile 390, static mockups,
not browser captures. Compared with branch `ui/workspace-screens` at `af95e03` (batch 1 on F1 `c83de5c`).
The atlas's status: **V** = adapt the viewer with data the report already has; **C** = concept, needs a contract,
service, data or real permissions. This file is the screen → route → real source → dependency → test matrix the
atlas asks for, for its 35 V entries.

## 1. Base: F1, F2 and F3

Batch 1 now sits on F3 (`d4d5f59`, which carries F2 `37a10a7`), fetched from `f2-f3-branches.bundle` after
`git bundle verify`. Branch `ui/workspace-screens-f3`. Batch 1's tables follow F3's row-button pattern (G-10), its
controls carry F3 focus keys (G-07), and UI-31 uses F2's identification vocabulary. The original `af95e03` on
`ui/workspace-screens` is left as it was.

## 2. Matrix for the V entries

| Atlas | View | Route now | Real source in `run.json` | Status on `af95e03` | Gap or dependency | Test |
|---|---|---|---|---|---|---|
| UI-06 | Overview | `#/overview` | `summary`, `kpis.consolidated_eur` | Exists | — | F1 suite |
| UI-13 | Data quality | `#/data` | `data_checks` | Built (batch 1) | — | `test_workspace_screens` |
| UI-14 | Validation errors | `#/data?file=` | `data_checks.anomalies` | Built | — | Same |
| UI-17 | Control results | `#/overview`, run card | whole report | Partial | Engine version, row counts and rules run in one place | To write |
| UI-19 | Control library | `#/controls` | spec, `summary.by_rule` | Built | — | Same |
| UI-20 | Control detail | `#/controls/<rule>` | spec, `policy`, findings | Built | Atlas adds a "Limit" row: link the rule's known limits | To extend |
| UI-22 | Exposures by type | `#/exposure` | `summary.at_risk_eur_by_exposure` | Built | Atlas shows the share-of-findings tick scale (today on the overview card only) | To extend |
| UI-23 | Exposure breakdown | `#/exposure/<e>` | same, `kpis.by_currency` | Built | — | Same |
| UI-24 | Register | `#/exceptions` | `findings` | Exists | F3 semantics on rebase | F1, F3 |
| UI-25 | Exception detail | `#/exceptions?sel=` | one finding | Exists | Amounts block (original currency → EUR) | To write |
| UI-29 | Evidence inspector | register detail | `evidence` | Partial | — | — |
| UI-30 | Source record | none | `evidence.sources` (file, key, line) | Not built | Citation only; the row content is not in the report | To write |
| UI-31 | Identification and integrity | `#/integrity` | loading path (F2), bytes, `report_body_sha256`, sidecar | Built | Identification block first, then internal integrity; independent verification "not performed", source signature "not available" | `test_identification_never_claims_provenance` |
| UI-37 | Report preview | none | `summary`, `kpis.by_currency`, `as_of_date` | Not built | Atlas says V (read-only, print). Batch 1 classed it as waiting for REV-010; reclassified as V | To write |
| UI-41 | Benchmark | `#/benchmark` | benchmark files | Exists | — | Existing |
| UI-50 | Anomaly detail | none | one `data_checks.anomalies` entry | Not built | — | To write |
| UI-57 | Findings by rule | `#/exceptions?rule=`, control detail | findings | Exists | — | Batch 1 |
| UI-59 | Exposure and currency | exposure detail, register detail | `kpis.fx_closing_rates`, `kpis.fx_closing_date`, `kpis.by_currency` | Built (batch 2) | The engine's closing rate (units for 1 EUR at the as-of date) beside each currency and on each non-EUR finding, cited to `fx_rates.csv`; stated as absent when the report gives none or dates it differently | `test_reference_patterns` |
| UI-62 | Register filters | `#/exceptions?…` | findings | Exists | — | Batch 1 |
| UI-66 | Compared values | register detail | `evidence.compared` | Exists | No per-field source in the report: no column per file | — |
| UI-67 | Evidence chain | register detail | `evidence.sources` | Exists | — | Existing |
| UI-68 | Report metadata | part of `#/audit` | `schema_version`, `tool`, `engine_version`, `as_of_date`, `status`, `audit_trail` | Partial | Gather the declared fields; no certificate | To write |
| UI-70 | Billing support queue | `#/queue` | R4, R5 findings | Exists | — | Existing |
| UI-78 | Audit and governance | `#/audit` | `policy`, `audit_trail`, `known_limits` | Exists | Batch 1 called this UI-38; the atlas's UI-38 is a server audit log (C) | Existing |
| UI-82 | Benchmark method | none | benchmark files and README text | Not built | Owner-approved text needed | To write |
| ETAT-01 | No report | empty state | — | Exists | — | Existing |
| ETAT-02 | Loading | atomic load | — | Exists (no visible indicator) | Visible indicator | To write |
| ETAT-03 to 05 | Refused, invalid, inconsistent | alert, last report kept | — | Exists (F1) | — | F1 suite |
| ETAT-06 | Valid blocked report | blocked views | `status: blocked` | Built | — | Batch 1 |
| ETAT-07 | No finding | — | `findings: []`, status ok | Untested | Overview and register with zero findings | To write |
| ETAT-08 | No search result | register | — | Exists | — | Existing |
| ETAT-09 | Session cleared | empty state | — | Exists | — | F1 suite |
| ETAT-10 | Source not verified | footer banner, UI-31 | loading path | Built (F2) | — | F2 suite, batch 1 |

## 3. Classification changes from batch 1's screen map

- **UI-08 Data sources**: atlas C (managing sources). Batch 1 shows only the read-only sources table of one run
  inside `#/data`, which belongs to UI-13; it does not claim UI-08.
- **UI-30, UI-37**: atlas V. Batch 1 had them at class 3. The atlas scope (citation only; read-only print synthesis)
  needs no new contract.
- **UI-38**: atlas C (persistent audit log). The existing Audit and governance screen is UI-78.

## 4. Owner decisions needed

1. **Navigation**: the atlas groups by module (Overview, Data and quality, Reconciliations, Exceptions and
   exposures, Actions and review, Reports and evidence, Administration; then Benchmark, Audit). Two of those groups
   would contain only C screens today. Batch 1 has Monitor, Controls and Proof, with no entry for C screens.
2. **Accent**: the atlas allows "an ultramarine panel or a small review signal". The attention pill already sits in
   the top bar on every screen; batch 1 adds no other accent.
