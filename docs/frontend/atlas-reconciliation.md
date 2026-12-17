# Atlas reconciliation (P0)

The full 94-entry matrix, one row per atlas entry, is [atlas-matrix.md](atlas-matrix.md).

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
| UI-17 | Control results | `#/overview`, `#/controls`, `#/data` | whole report | Covered (batch 3 decision) | No screen of its own: the run card, the control library and data quality already show each field the atlas lists | Existing suites |
| UI-19 | Control library | `#/controls` | spec, `summary.by_rule` | Built | — | Same |
| UI-20 | Control detail | `#/controls/<rule>` | spec, `policy`, findings, `known_limits` | Built (batch 1, limits batch 3) | Limits in two labelled lists: the report's `known_limits` naming the rule, and `contracts/README.md` Known limits. R2, R5 and R6 show no combined amount | `test_atlas_batch3`, `test_rule_limits_match_the_specification` |
| UI-22 | Exposures by type | `#/exposure` | `summary.at_risk_eur_by_exposure`, findings count | Built (share scale batch 3) | — | `test_atlas_batch3` |
| UI-23 | Exposure breakdown | `#/exposure/<e>` | same, `kpis.by_currency` | Built | — | Same |
| UI-24 | Register | `#/exceptions` | `findings` | Exists | F3 semantics on rebase | F1, F3 |
| UI-25 | Exception detail | `#/exceptions?sel=` | one finding | Exists | Amounts block (original currency → EUR) | To write |
| UI-29 | Evidence inspector | register detail | `evidence` | Partial | — | — |
| UI-30 | Source record | `#/source/<file>?line=&key=` | `evidence.sources`, `audit_trail.inputs` | Built (batch 3) | The citation always; the row only from a copy the reader loads whose SHA-256 is the engine's and whose cited line holds the key. Line numbers follow Python's csv reader | `test_atlas_batch3` |
| UI-31 | Identification and integrity | `#/integrity` | loading path (F2), bytes, `report_body_sha256`, sidecar | Built | Identification block first, then internal integrity; independent verification "not performed", source signature "not available" | `test_identification_never_claims_provenance` |
| UI-37 | Report preview | `#/report` | `summary`, `data_checks`, `known_limits` | Built (batch 3) | Read-only; browser print; exposures each on their own; no amount for multi-exposure rules | `test_atlas_batch3` |
| UI-41 | Benchmark | `#/benchmark` | benchmark files | Exists | — | Existing |
| UI-50 | Anomaly detail | `#/data/a<n>` | one `data_checks.anomalies` entry | Built (batch 3) | Opens its row in UI-30 | `test_atlas_batch3` |
| UI-57 | Findings by rule | `#/exceptions?rule=`, control detail | findings | Exists | — | Batch 1 |
| UI-59 | Exposure and currency | exposure detail, register detail | `kpis.fx_closing_rates`, `kpis.fx_closing_date`, `kpis.by_currency` | Built (batch 2) | The engine's closing rate (units for 1 EUR at the as-of date) beside each currency and on each non-EUR finding, cited to `fx_rates.csv`; stated as absent when the report gives none or dates it differently | `test_reference_patterns` |
| UI-62 | Register filters | `#/exceptions?…` | findings | Exists | — | Batch 1 |
| UI-66 | Compared values | register detail | `evidence.compared` | Exists | No per-field source in the report: no column per file | — |
| UI-67 | Evidence chain | register detail | `evidence.sources` | Exists | — | Existing |
| UI-68 | Report metadata | `#/integrity`, card "Declared in the file" | `schema_version`, `tool`, `engine_version`, `as_of_date`, `status`, `kpis`, `privacy`, `row_counts` | Built (batch 3) | Labelled a declaration, not a certificate | `test_atlas_batch3` |
| UI-70 | Billing support queue | `#/queue` | R4, R5 findings | Exists | — | Existing |
| UI-78 | Audit and governance | `#/audit` | `policy`, `audit_trail`, `known_limits` | Exists | Batch 1 called this UI-38; the atlas's UI-38 is a server audit log (C) | Existing |
| UI-82 | Benchmark method | `#/benchmark/method` | `engine/benchmark.py`, `tools/generate_blind_test.py`, README Benchmark; figures from `ui/benchmark_*.json` | Built (batch 3) | States the procedure, each score, the pass criteria (tested against the scorer) and what the result does not establish | `test_atlas_batch3`, `test_ui` |
| ETAT-01 | No report | empty state | — | Exists | — | Existing |
| ETAT-02 | Loading | `#loading` live region outside the report | — | Built (batch 3) | Announced; the report on screen is not redrawn until the candidate validated | `test_atlas_batch3`, F1 G-04 |
| ETAT-03 to 05 | Refused, invalid, inconsistent | alert, last report kept | — | Exists (F1) | — | F1 suite |
| ETAT-06 | Valid blocked report | blocked views | `status: blocked` | Built | — | Batch 1 |
| ETAT-07 | No finding | every screen | `findings: []`, status ok | Built (batch 3) | Register says the report has no finding | `test_atlas_batch3` |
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
