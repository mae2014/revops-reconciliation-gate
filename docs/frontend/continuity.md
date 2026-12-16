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
