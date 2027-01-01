# Screen map: the 40-screen inventory against what exists

Project G01-P03, product RevOps Reconciliation Gate. Frontend workstream (Mae Mpah and the designated frontend coding
agent, `UI_HANDOFF.md`, decision REV-DEC-009). Written 2026-12-16 on branch `ui/workspace-screens`, from the viewer at
commit `c83de5c` (increment F1, `docs/viewer-acceptance.md`).

This file classifies every screen in the owner's inventory and says, for each one, what it needs before it can be
built honestly. It is the frontend's reading of `USER_JOURNEY.md`. It does not claim that a journey is implemented:
the **Class** column does.

## 1. What the frontend is today

- A static viewer (`ui/`): `index.html`, `app.js`, `styles.css`, self-hosted fonts. No build step, no framework, a
  strict Content-Security-Policy (`style-src 'self'`, no inline script), no storage beyond the tab's memory.
- One input: a `run.json` written by the engine (schema 2.0), either the synthetic demo or a file the reader picks.
  The viewer validates it completely before showing it (`docs/viewer-acceptance.md`) and never computes a financial
  figure of its own.
- No server, API, identity, persistence or multi-user state. `KNOWN_LIMITATIONS.md` lists these as absent; the
  engineering workstream is building the domain model (`rrg_workspace`, REV-002A to REV-002C), not yet merged.

So a screen is **fully functional** only if everything it shows comes from `run.json`, the published contracts, or a
computation the specification itself defines and the viewer can reproduce exactly (a SHA-256).

## 2. Classes

| Class | Meaning | Rule for the frontend |
|---|---|---|
| **1. Fully functional** | Works today on real engine output | Built, tested in a browser, EN and FR, 1440 and 390 px |
| **2. Exists, needs extension** | A screen covers part of it | Extend only with data `run.json` already carries |
| **3. Waiting for a backend dependency** | Needs a contract or service the engineering workstream owns | Not built. No placeholder presented as working |
| **4. Future architecture** | Needs identity, tenancy or persistence that no work package schedules before the release | Not built. Listed in the scope notes |

The directive forbids fake login, fake permissions, fake persistence, unsupported metrics and decorative buttons. A
class 3 or 4 screen therefore does not appear in the menu at all, not even disabled.

## 3. The inventory

Route is the screen's address in the viewer (`#/...`, see `navigation-map.md`). Role is the business
responsibility from `USER_JOURNEY.md` §4; the viewer enforces no role (there is no identity).

### Access and workspace

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-01 | Login | 4 | None | Identity session | Identity provider, sessions (none planned for 2026-12-30) | All |
| UI-02 | Invitation | 4 | None | Invitation token | Identity, tenancy | Administrator |
| UI-03 | Account security | 4 | None | Credential and factor state | Identity | All |
| UI-04 | Workspace selection | 4 | Sidebar entry modes: "Open demo", "Load run.json" | Workspace list | Persistent workspace (`rrg_workspace`, not a service yet) | All |
| UI-05 | Organisation overview | 3 | None | Entity hierarchy, runs per entity | REV-002C canonical entities; multi-run storage | CFO / Operating Partner |
| UI-06 | Executive monitor | 2 | `#/overview` attention panel and figures row | `summary`, `kpis.consolidated_eur` | None for one run; history needs REV-008 | CFO, Financial Controller |
| UI-07 | Entity dashboard | 3 | None (`entity_id` in a finding is a deal, invoice or movement, not a legal entity) | Legal entity scope | REV-002C entities | Financial Controller |

### Data

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-08 | Data sources | **1** | `#/data`, source files table | `audit_trail.inputs`, `audit_trail.contracts`, `row_counts`, `data_checks` | None | Finance Operations |
| UI-09 | Import data | 3 | "Load run.json" imports the engine's report, not source CSVs | Five CSV contracts (`contracts/*.contract.json`) | An engine run behind an API, or the engine in the browser (not planned) | Finance Operations |
| UI-10 | Column mapping | 3 | None (the contracts fix the columns) | Mapping onto the contracts | Same as UI-09, plus a mapping contract | Finance Operations |
| UI-11 | Dataset preview | 3 | None | Source rows | Same as UI-09 | Finance Operations |
| UI-12 | Import history | 3 | None | Import records | Persistence | Finance Operations |
| UI-13 | Data quality overview | **1** | `#/data`, status per file and point-in-time exclusions | `data_checks` | None | Finance Operations, Control Owner |
| UI-14 | Validation errors | **1** | `#/data?file=...`, anomaly table filtered by file | `data_checks.anomalies` | None | Finance Operations |

### Reconciliation and controls

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-15 | New reconciliation run | 3 | None (runs are made with `python -m engine.cli`) | Run request | Run API (none planned) | Financial Controller |
| UI-16 | Run progress | 3 | None (the engine is a synchronous batch) | Job status | Job API | Financial Controller |
| UI-17 | Run results | 2 | `#/overview` and the sidebar run card | The whole `run.json` | None | Financial Controller |
| UI-18 | Run comparison | 3 | None | Two runs and the engineering definition of a comparable change | REV-008 historical comparison contract | Financial Controller, Reviewer |
| UI-19 | Control library | **1** | `#/controls` | Specification (`contracts/README.md`), `summary.by_rule`, `summary.at_risk_eur_by_rule` | None | Control Owner |
| UI-20 | Control detail | **1** | `#/controls/<rule>` | The above plus `policy` and the rule's findings | None | Control Owner |
| UI-21 | Control configuration | 3 | Thresholds shown read-only in UI-20 | `revops_policy.csv` changes, with approval | Engineering: governed threshold change and a re-run | Control Owner |

### Exposure and exceptions

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-22 | Exposure overview | **1** | `#/exposure` | `summary.at_risk_eur_by_exposure` | None | CFO, Financial Controller |
| UI-23 | Exposure breakdown | **1** | `#/exposure/<exposure>` | The above, `kpis.by_currency`, `kpi_definitions`, findings | None | Financial Controller |
| UI-24 | Exception inbox | 2 | `#/exceptions` (search, filters, keyboard) | `findings` | Triage state needs REV-007 | Finance Operations |
| UI-25 | Exception detail | 2 | `#/exceptions?sel=...`, with links to its control, exposure and the integrity check | One finding with `evidence` | Lifecycle needs REV-007 | Finance Operations |
| UI-26 | Assignment | 3 | Owner shown as the accountable function | Assignment record | REV-007 lifecycle, identity, persistence | Financial Controller |

### Investigation and evidence

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-27 | Investigation workspace | 3 | None | Case, notes, history | REV-007 | Finance Operations |
| UI-28 | Root cause analysis | 3 | None. The viewer must not infer a cause | Engineering's root-cause contract | REV-007 | Finance Operations, Reviewer |
| UI-29 | Evidence inspector | 2 | Evidence chain and compared values in UI-25 | `evidence.sources`, `evidence.compared` | None for what exists; lineage needs REV-006 | Internal Auditor |
| UI-30 | Source record viewer | 3 | `file:line` references only | The cited source rows | REV-006 evidence service | Internal Auditor |
| UI-31 | Integrity verification | **1** | `#/integrity` | The loaded bytes, `audit_trail.report_body_sha256`, `sample_run.json.sha256` or a `run.json.sha256` the reader loads | None | Internal Auditor |

### Remediation, review, reporting and administration

| ID | Screen | Class | Today | Data contract | Backend dependency | Role |
|---|---|---|---|---|---|---|
| UI-32 | Remediation board | 3 | `#/queue` lists R4 and R5 findings to work, without state | Remediation records | REV-007 | Billing Operations, AR |
| UI-33 | Recovery detail | 3 | None. Potential recovery is not realized recovery | Verified recovery evidence | REV-007, REV-006 | Treasury, AR |
| UI-34 | Review queue | 3 | None | Pending verification items | REV-007 | Reviewer |
| UI-35 | Review detail | 3 | None | Verification decision and evidence | REV-007 | Reviewer |
| UI-36 | Report centre | 3 | The report is the `run.json` itself | Reporting contract | REV-010 | Financial Controller, Auditor |
| UI-37 | Report preview | 3 | None | Same | REV-010 | Same |
| UI-38 | Audit history | 2 | `#/audit` shows the audit trail of one run | Event history across runs | Persistence, REV-010 | Internal Auditor |
| UI-39 | Users and permissions | 4 | None | Users, roles | Identity, authorization | Administrator |
| UI-40 | Settings | 2 | Language only (EN, FR), per tab | Preferences | Persistence for anything beyond the tab | All |
| — | Benchmark | **1** | `#/benchmark`, preserved unchanged | `benchmark_blind.json`, `benchmark_sample.json` | None | Evaluator |

Count (40): class 1, eight screens (UI-08, 13, 14, 19, 20, 22, 23, 31), plus the preserved Benchmark; class 2,
seven (UI-06, 17, 24, 25, 29, 38, 40); class 3, twenty (UI-05, 07, 09 to 12, 15, 16, 18, 21, 26 to 28, 30, 32 to 37);
class 4, five (UI-01 to 04, 39).

## 4. States every built screen handles

| State | What the reader sees | Where it is tested |
|---|---|---|
| Loading | Nothing changes until the candidate report is fully validated and fingerprinted; the previous report stays | `tests_browser/test_load_integrity.py` (G-03, G-04) |
| Empty (no report) | "No report loaded" with the two ways in; every screen | Existing empty state |
| Blocked report | The controls show **Not run**, never "No finding"; exposure says no control ran; the data screen leads with the validation errors | `test_a_blocked_report_never_shows_a_control_as_run` |
| Refused report | An alert with the reason and its category, the last valid report kept | F1 suite |
| Empty population | "No finding in this exposure", "This control found nothing in this run", with the scope of that statement | Batch 1 suite |
| Fingerprint unavailable | "Not computed" with the reason (no Web Crypto on an insecure page) | Integrity view |
| Unknown address | Falls back to the screen's list (an unknown control opens the library) and drops filters this report cannot hold | `test_an_unknown_address_falls_back_without_error` |

## 5. Acceptance criteria of batch 1

Each holds in Chromium at 1440 and 390 px, in English and French, with no console error and no horizontal scroll
(`tests_browser/test_workspace_screens.py`, 15 tests, plus `tests/test_ui.py`).

- **UI-22, UI-23.** Each exposure shows the engine's own EUR total (`summary.at_risk_eur_by_exposure`) and is never
  added to another; the breakdown by currency is `kpis.by_currency`, in each currency, unconverted; "Open the n
  findings" opens exactly that population in the register, and "Back to" returns to the exposure.
- **UI-19, UI-20.** The nine controls appear with the engine's count and EUR total per rule. Owners, exposures and
  thresholds are the engine's and the contract's (a unit test reads both; four mutations were each caught). The
  thresholds shown are the values of this run's `policy`. A control row opens with Enter as well as a click.
- **UI-08, UI-13, UI-14.** Every input file appears with its row count, contract, check status and fingerprint; a
  blocked report shows its validation errors, filterable by file.
- **UI-31.** The demo's file digest equals `sample_run.json.sha256` and its recomputed seal equals
  `report_body_sha256`; a local report is compared with a `run.json.sha256` the reader loads; a report edited after
  sealing shows "Does not match" and says what that can mean. The screen states that a fingerprint proves the report
  was not altered, not where the data came from.

## 6. Next batches, in order

1. **Evidence inspector (UI-29) extension**: one screen per cited source row, grouped by file, with the compared
   values beside it; no source row content until REV-006 delivers it.
2. **Run results (UI-17) and executive monitor (UI-06)**: row counts, engine version, rules run, and a route from
   every headline to its population (most already exist).
3. **Exception lifecycle (UI-24 to UI-27, UI-32 to UI-35)** once REV-007 publishes the lifecycle contract of
   `USER_JOURNEY.md` §5. Until then the register stays read-only.
4. **Run comparison (UI-18)** once REV-008 defines what two comparable runs are.
5. **Reports (UI-36, UI-37)** once REV-010 defines the reporting contract.

Classes 3 and 4 need decisions from the engineering workstream or the owner; they are listed in `continuity.md`.
