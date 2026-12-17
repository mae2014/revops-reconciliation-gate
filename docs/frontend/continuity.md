# Frontend continuity record

Workstream: frontend (G01-P03), under `UI_HANDOFF.md` and decision REV-DEC-009. Newest entry last.
Target: Professional Evaluation Release, 2026-12-30, conditional on end-to-end acceptance. Nothing here authorizes a
merge, a deployment or a release.

## FE-001: reconciliation and batch 1 (2026-12-16)

**Base.** Branch `ui/workspace-screens`, worktree `revops-frontend-workspace`, from `c83de5c` (increment F1 on
`integrate/f1-browser-ci`, pushed as `claude/ui-load-integrity`), the most recent viewer commit. F1 is not merged into
`main`; this branch must be rebased on whatever F1 becomes. `main` is `74304cf`.

**Reconciled.** The viewer is the static `ui/` described in `screen-map.md` §1. The engineering workstream has
`rrg_workspace` money and identity foundations on unmerged branches (`feat/workspace-money`,
`feat/workspace-identity`, `feat/workspace-entities`); none is a service the viewer can call. No engine, contract,
security or workflow file was changed here.

**Inputs not available in this session.** The owner's 40-screen inventory file and the 16 numbered visual
references were not supplied as files; the inventory was taken from the directive's list and the references from
their names. Their influence (information architecture and interaction patterns only, never visual identity):

| Ref | Product | Used for |
|---|---|---|
| 01 | Vercel | Grouped navigation; every screen addressable |
| 03 | BlackLine | Exposure overview as separately totalled positions |
| 06 | Microsoft Purview | Control library with status per control; data quality per source |
| 09 | Linear | Return to the originating filtered list from an item |
| 11 | Microsoft Purview | Finding → control → source file, and fingerprints, as one chain |

References 02, 04, 05, 07, 08, 10, 12 to 16 inform screens of classes 3 and 4, not built.

**Built (class 1).** UI-08, UI-13, UI-14 (data), UI-19, UI-20 (controls), UI-22, UI-23 (exposure), UI-31
(integrity). Extended: register links to control, exposure and integrity; addresses and browser history for every
screen; breadcrumb back to the list from a detail.

**Changed outside `ui/` and `docs/frontend/`.** `docs/design-system.md` (frontend-owned); `tests/test_ui.py` (two
tests); `tests_browser/test_workspace_screens.py` (new); `README.md` test count 348 → 350, which
`tests/test_repository.py` requires.

**Evidence.** `make verify`: all gates passed (350 tests). Browser suite with `RRG_BROWSER_REQUIRED=1`: 77 passed
(62 F1 + 15 batch 1). Mutations of owner, exposures, thresholds and the view table each caught by `tests/test_ui.py`.
Checked by hand in Chromium at 1440 and 390 px, EN and FR, no console message. A 2 px overflow at 390 px in French
(page-head actions) was found by the new suite and fixed.

**Decisions taken.**
- No class 3 or 4 screen is shown, even disabled: a disabled entry is a non-functional control presented in the
  product.
- Rule text in the control library is the contract's, in English, with a French translation; a test ties owners,
  exposures and thresholds to the engine and the contract. Severity and amount wording is not tested textually: a
  change to `contracts/README.md` §Rules must be mirrored by hand (open question 3).
- The integrity screen recomputes the report seal in the browser. It matches the engine on the demo. A report
  serialized differently would show "Does not match"; the screen says so instead of calling it tampering.
- Reading a local report is now byte-exact (`readAsArrayBuffer` and a strict UTF-8 decoder) so its fingerprint is the
  file's. A file that is not valid UTF-8 is refused as a file error; previously it was decoded with replacement
  characters.

**Open questions for the engineering workstream.**
1. REV-007: the exception lifecycle contract (states, transitions, evidence for closure) unblocks UI-24 to UI-27 and
   UI-32 to UI-35.
2. REV-006: will source rows be served, and under which access rule? Unblocks UI-30.
3. Should `run.json` carry the rule definitions (trigger, amount basis, severity) so the viewer stops mirroring
   `contracts/README.md`? That is a report contract change, so it is theirs to decide.
4. REV-008 and REV-010: comparison and reporting contracts (UI-18, UI-36, UI-37).
5. Should the browser suite join CI (proposed already by F1)?

**Next.** Rebase on F1 once it lands; batch 2 per `screen-map.md` §6 (evidence inspector, run results).

## FE-002: batch 1 on F3, atlas reconciled (2026-12-16)

**Base.** `ui/workspace-screens-f3`: batch 1 rebased on F3 `d4d5f59` (F2 `37a10a7`, F1 `c83de5c`), both fetched from
`~/Downloads/f2-f3-branches.bundle` after `git bundle verify` (prerequisite `c83de5c` present). `af95e03` on
`ui/workspace-screens` is unchanged. Conflicts: `README.md` (test count, now 351 = F3's 349 + batch 1's 2) and
`tests/test_ui.py` (both sides appended tests; both kept). `ui/` merged without conflict.

**Aligned with F2 and F3.** Batch 1's clickable rows now use F3's real button in the first cell (G-10) instead of a
focusable row; the data file filter and the sidecar input carry F3 focus keys (G-07); UI-31 is renamed
"Identification and integrity" and opens with an identification block that uses F2's identity text, states that
independent verification is not performed and that no source signature exists.

**Atlas.** `docs/frontend/atlas-reconciliation.md` maps the atlas's 35 V entries to routes, real fields and tests.
Its 59 C entries are not built.

**Ownership.** Batches 2.1 to 2.3 belong to the second session (owner's decision), in its own worktree
(`ui/reference-adaptation`). This session does not touch them.

**Evidence.** `make verify`: all gates passed (351 tests). Browser suite with `RRG_BROWSER_REQUIRED=1`: 120 passed
(62 F1 + 16 F2 + 26 F3 + 16 batch 1). axe-core was not run on batch 1's screens: F3's axe run is recorded in its
evidence, axe is not in the repository, and fetching it needs the owner's approval.

## FE-003: batches 2.1 to 2.3 on batch 1 (2026-12-16)

**Ownership.** The owner gave this session exclusive ownership of batches 2.1 to 2.3 in
`~/Desktop/revops-gate-ui-adaptation` (`ui/reference-adaptation`). The previous session's uncommitted work was
committed unchanged as `2c0273f` (kept on `wip/reference-adaptation-c83de5c`) and rebased onto `e6b21c8`.

**Kept from that work.** Register rows show the engine's EUR amount and the finding's position; detail shows each
source row with its input file fingerprint; compared values follow the language's notation without changing; billing
queue segments with counts and a search; an in-memory session log in Audit (events of this page only, nothing stored).
Rebase conflicts resolved for F3: listbox `aria-selected` and roving tab stop (G-09), keys only inside the list (G-08),
focus keys on every new control that redraws (G-07). Its duplicate `fingerprint` string key renamed `inputFp`.

**The four corrections.**
1. Exchange rate: every non-EUR finding states the engine's own closing rate (`kpis.fx_closing_rates`, units for
   1 EUR at `fx_closing_date`), never a rate derived by the viewer. It is shown only when well formed and dated at
   `as_of_date` (the date the engine converts every finding at, `engine/rules/common.py`); otherwise the screen says
   the report gives none. The exposure breakdown shows the rate beside each currency.
2. Traceability: the rate has its own line in the evidence chain (`fx_rates.csv` and its SHA-256), with the
   `fx_closing_rate` known limit. The queue no longer shows totals the viewer added up.
3. Aggregation: the queue spans three exposures; it now shows a count per exposure, each linking to that exposure,
   whose EUR total is the engine's (`summary.at_risk_eur_by_exposure`). No sum across or within exposures.
4. Colours: the risk colour used for "Report refused" in the session log is removed; the attention pill stays the one
   accent.

**Evidence.** `make verify`: all gates passed (351 tests). Browser suite: 134 passed (120 + 14 batch 2). Mutation
checks: restoring the red event colour fails `test_no_unauthorised_accent_in_the_new_patterns`; accepting a rate
dated off the as-of date fails `test_missing_or_misdated_rate_is_stated_never_derived`. 22 screen states at 390 px,
EN and FR: no horizontal scroll, no console message. The test checks the shown rate reproduces the engine's EUR amount
to the cent for every non-EUR currency in the demo.

**Not done.** axe-core not run on the new patterns (not in the repository). Not pushed, no PR, not merged.

## FE-004: batch 3, the remaining supported atlas screens (2026-12-17)

**Base.** `ui/batch3-atlas-screens` from `0fc8884`, in `~/Desktop/revops-gate-batch3`. `0fc8884` and
`c40d69b` are delivered in `~/Desktop/G01-P03-Frontend-Integrated.bundle` (complete, verified by an independent
clone that passes every gate).

**Built.** UI-30 source record, UI-37 report preview, UI-50 anomaly detail, UI-68 declared metadata, UI-20 rule
limits, UI-22 share scale, ETAT-02 loading, ETAT-07 no finding. UI-17 is covered by existing screens. UI-82 waits
for owner-approved text.

**Correction to batch 1.** The control library and control detail showed `summary.at_risk_eur_by_rule` for every
rule. R2, R5 and R6 each produce several exposures of opposite economic meaning, so that engine total adds, for
example, revenue leakage to money owed to customers. Those three now show "Several exposures" and no amount;
single-exposure rules keep their total. The report preview follows the same rule.

**Decisions.**
- The source row is never shown from the report alone (it holds only the citation). The reader may load the input
  file; the viewer shows the row only if the file's SHA-256 equals `audit_trail.inputs[file]` and the cited key is
  on the cited line. Records are numbered as Python's `csv.reader` reports `line_num`. Nothing is stored or sent.
- The loading signal is a live region outside `#main`, so announcing a load never redraws the report on screen
  (F1 G-04 relies on the next draw of `#main` being the candidate's).

**Evidence.** `make verify`: all gates passed (352 tests; README updated). Browser suite: 148 passed (134 + 14
batch 3). Mutation checks, each caught: a combined amount for a multi-exposure rule, the key check removed, the row
shown without the hash match, no loading state, a rule limit not in the specification. 28 screen states at 390 px
in EN and FR: no horizontal scroll, no console message.

**Not done.** axe-core not run. Not pushed, no PR, not merged.

## FE-005: UI-82 benchmark method and the 94-entry matrix (2026-12-17)

**Repository isolation checked first.** This session's own folder is a worktree of the CIO repository
(`/Users/maempah/.git`, origin `cio-portfolio-briefing-agent`, branch `claude/revops-frontend-build-7b87fa` at
`032574b`, clean). Its "−30,879" is the comparison of that branch with the CIO `main`: the branch has no common
ancestor with it. No Gate commit exists there and nothing was written there. Every Gate change is in the Gate
repository (`~/Desktop/revops-reconciliation-gate/.git`, origin `revops-reconciliation-gate`).

**Bundle.** `~/Desktop/G01-P03-Frontend-Integrated-B3.bundle` holds `ui/batch3-atlas-screens` (`3339fa5`),
`ui/reference-adaptation` (`0fc8884`) and `ui/batch2-reference-patterns` (`c40d69b`). The first bundle is kept
unchanged. An independent clone matched commit counts (50, 49, 49) and trees, `git fsck` clean, all gates passed.

**UI-82** (`#/benchmark/method`): procedure, what each score measures, pass criteria, the two datasets, and what
the result does not establish, all stated from `engine/benchmark.py`, `tools/generate_blind_test.py` and the
README. The criteria are tested against the scorer's constants; dates and counts are read from
`ui/benchmark_*.json`. The EUR gap is described as a scoring check that adds every exposure, not an exposure figure.

**Matrix.** `atlas-matrix.md` lists all 94 atlas entries from `atlas-screen-map.csv` (the atlas file, unchanged):
35 V entries built or covered, 59 C entries not built, each with its backend dependency. A test checks the list.
