# User journey: what the viewer supports

The frontend's status against `USER_JOURNEY.md` (the functional architecture of 2026-12-15, kept by the engineering
workstream in its continuity worktree, not yet in the repository). This file does not change that document; it records,
for each of its stages and acceptance points, which screen serves it today and what is missing.

## 1. Primary operating journey (`USER_JOURNEY.md` §2)

| Stage | Supported today | Screen | Missing |
|---|---|---|---|
| 01 Workspace and organisation | Demo or one local report per tab | Sidebar | Workspaces, organisations (class 4) |
| 02 Entity, period, control scope | Period = the report's as-of date; all nine controls | Sidebar run card | Entity and scope selection (REV-002C) |
| 03 Data sources and import | Sources the run read, read-only | Data sources and quality | Import of source CSVs (UI-09 to UI-12) |
| 04 Data quality gate | **Yes** | Data sources and quality | — |
| 05 Financial reconciliation | Results of the engine's run | Overview | Starting a run (UI-15, UI-16) |
| 06 Financial control execution | **Results per control** | Control library, control detail | Configuration (UI-21) |
| 07 Executive command centre | **Yes, for one run** | Overview, Exposure | History (REV-008) |
| 08 Exception triage and assignment | Triage by filter and search; owner function shown | Exceptions register | Assignment, triage state (REV-007) |
| 09 Investigation and root cause | Evidence and recommended action per finding | Exceptions register | Cases, root cause (REV-007) |
| 10 Evidence inspection, calculation replay | Evidence chain, compared values, rule definition, thresholds applied | Register, control detail | Source rows (REV-006) |
| 11 Remediation and recovery | Work list for R4 and R5 | Billing support queue | Remediation state, realized recovery (REV-007) |
| 12 Independent verification | **Integrity of the report** | Identification and integrity | Verification of a remediation (REV-007) |
| 13 Verified closure or reopening | No | — | REV-007 |
| 14 Reporting and audit evidence | The report, its fingerprints, its audit trail | Integrity, Audit and governance | Report centre (REV-010) |
| 15 Historical comparison | No | — | REV-008 |

## 2. First-use acceptance (`USER_JOURNEY.md` §9)

| An evaluator can | Status | How |
|---|---|---|
| Understand the product's scope | Yes | Banner, overview lead, known limits in Audit |
| Load the synthetic evaluation scenario | Yes | Opens by default; "Open demo" |
| Identify the largest exposures | Yes | Attention panel, Exposure |
| Trace an exception to source records | Partly | `file:line` and key per source row; the row itself needs REV-006 |
| Understand the amount calculation | Yes, from batch 1 | Control detail: definition, amount basis, severity, thresholds of the run |
| Complete supported investigation actions | Partly | Filter, search, open the evidence, copy a ticket; no state change exists to complete |
| Verify a supported resolution | No | REV-007 |
| Export an evaluation report | Partly | The `run.json` and its checksum are the export; integrity is checkable in the viewer |
| Understand all documented limitations | Yes | Audit and governance, known limits; `screen-map.md` |

## 3. Failure and alternative journeys (`USER_JOURNEY.md` §7)

| Situation | Behaviour |
|---|---|
| Missing input, invalid schema | The engine blocks the run; the viewer shows **Not run** on every control and leads the data screen with the errors |
| Missing FX coverage | Reported by the engine as a validation anomaly; same as above |
| Report not of a supported version or inconsistent | Refused, the previous report kept (F1) |
| Report altered after sealing | Identification and integrity: "Does not match", with what that can mean |
| Empty population | Stated, with the scope of what "no finding" covers |
| Blocked data | Never represented as a successful run: no control status, no exposure, no figure |
| Historical comparison unavailable | No screen claims it |
