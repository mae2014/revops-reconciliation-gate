# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- `carnets` finds the invoices cited by a payment without trying every number on every label. Same result, checked against the rule
  itself. On invented data, 20,000 contracts, invoices and payments went from 24.6 s to 5.2 s; 80,000 of each take 23.5 s.

### Added
- **The application finds the columns by itself**: it proposes columns under other titles, in French and English, checks that the cells
  fit, and lets one answer stand for a column that does not exist. The person confirms once. First remark of the first user.
- **Installed application** (`local_app/`, [rules](docs/local-app.md)): an icon on macOS and Windows, the three-table control on screen
  in six currencies, columns confirmed once, findings grouped by cause, an alert threshold per currency, the file and line behind each
  figure, and a new reading when a file changes. Nothing leaves the computer and no finding is stored. Installers are not tried on a
  real Mac or PC yet: CI runs them on both systems.
- **Excel workbooks and tables found by their columns** ([rules](docs/onboarding-files.md)): `carnets` reads `.xlsx` and CSV files
  under any name, and refuses two tables for one role. `verifier` and `rapport` read `.xlsx` under the fixed names. Struck-through
  text, merged cells, Excel errors, hidden decimals and dates already swapped by Excel are refused with their place. Standard library
  only. Tried on invented workbooks, including one saved by LibreOffice; no workbook of a real company yet.
- **Onboarding step** (`python -m onboarding`, in French): templates, conversion of a client's exports, plain error
  messages and a one-page summary with the client's own references. The engine and its contracts are unchanged.
  It starts with a double click on macOS and Windows.
- **Fictional Douala distributor** (`scenarios/douala/`): 34 customers, 24 cases and an answer key, in XAF, XOF, KES and
  EUR, with deliveries, milestones, amendments, credit notes, withholding and grouped payments. It is a public
  development set for the next contract model. The engine does not read it; no blind score is claimed.
- **Billing review** (`python -m rrg_workspace FOLDER --date YYYY-MM-DD`, local candidate, in French): compares the exact
  amount a contract allows with the invoices, amendments and credit notes. It covers deliveries, milestones and
  schedules, in EUR, USD, GBP, KES, XAF and XOF. A price cut nobody approved is a question (`to_justify`), not a loss.
  Specification: `specs/workspace/v0.2/billing-review.md`. The engine and the viewer are unchanged.
- **Cash review** (same command): says which late invoices may be reminded, which must not be yet and why, and which money
  received is not matched. It handles grouped, partial, pending, returned and mobile-money payments, withholding certificates
  and payments by another company. Specification: `specs/workspace/v0.2/cash-review.md`.
- **Three hand-kept tables** (`python -m onboarding carnets`, local candidate, in French): reads untidy contracts, invoices and
  receipts, announces what it assumed, and proposes how a receipt covers several invoices, to be confirmed. Rules:
  `docs/onboarding-ledgers.md`. Guide in French: `docs/guide-trois-tableaux.md`.
- **One viewer**: the workspace screens (exposure, control library, data quality, identification and integrity, report preview,
  source record), their fixes for phones, keyboard and evidence checks, and the plain wording of 17 December are now one
  version. Fingerprints and technical names start folded under "Technical details"; long lists are drawn a page at a time.
  175 browser tests and the axe-core checks run in their own CI job.
- **Large volumes**: `python -m onboarding rapport` cuts files above the engine's limits into parts of whole deals, runs the
  engine on each and joins the results. Tests compare the joined register, page and totals with a single run, cell by cell.
- **Wrong lines set aside**: one wrong line no longer stops the three-table control. Its customers leave the control, or their
  reminders are suspended when the line is a receipt, and the output starts with what is missing.

### Fixed
- **No reminder while a payment is being reconciled.** R4, and R5 on an invoice marked paid, told the billing
  team to remind, retry or contact the customer even when a linked payment was pending or in another currency,
  or when R2 disputed the invoice currency. Their next step now asks for a reconciliation first. Situations,
  amounts, severities and exposures are unchanged.

## [1.1.0] - 2026-12-08

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- **Viewer in the CIO Control grammar**, after the author's review of two passes ("use the same UI as CIO
  Control"). Studio canvas, sidebar with the control in view and grouped navigation, breadcrumb and attention
  pill, light Urbanist titles, one ultramarine panel that says what needs human review with the four largest
  items, a figures row with "To do" links, exposure by type on a tick scale, flow bars for signed -> billed and
  billed -> collected, a two-pane findings register (search, filters, arrow keys; tiles, next step, evidence
  rows, values compared). Fonts: Urbanist, Geist and Geist Mono, the files CIO Control ships (SIL OFL 1.1).
  Motion: one sequence on arrival, page changes that follow the menu, presses; no figure animates and nothing
  follows the pointer (a test keeps it so). `docs/design-system.md` records the grammar.

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- **Viewer redesign.** Left navigation; an exposure strip (one card per exposure, its share of the total and
  its number of findings; a card opens the register filtered on it); a flow band showing where the money
  stops between signed and billed (ARR) and between billed and collected (due to date), as two stages
  because their bases differ; findings by rule next to the data checks; an evidence chain in each finding
  (CRM, billing, bank rows). The headline total is summed in integer cents, never in floating point.
- **Typography.** Urbanist (SIL Open Font License 1.1), Latin subset, served from the demo's own origin
  (`ui/fonts/`, with its licence). It has no tabular figures, so every amount uses a system face that has
  them. The register gains an exposure filter; French dates read 30/11/2026.
- `ops/integrity.py` checks the two font files on the live demo too.

### Fixed
- Release notes are the tagged version's `CHANGELOG.md` section only (`tools/release_notes.py`); the
  v1.0.0 release carried the whole file. The script fails closed when the section is missing, empty or
  duplicated.

## [1.0.0] - 2026-12-03

First public release.

### Fixed (second independent review, before publication)
- **One problem, one finding.**
  - R4 and R5 skip duplicate copies (R8's) and invoices without a won deal (R2's).
  - On an overbilled invoice, R4 and R5 work on the contract amount, so the overbilled part is counted
    once, by R2.
  - R2 without obligation is a customer liability only once cash came in; before that it is `to_verify`.
- **Run cost no longer grows with the age of a deal.** Due periods are computed arithmetically: 2,000 deals
  closed in year 1 went from about 36 s to under a second (threat T11).
- **Collection KPIs reconcile with the register.** Duplicates and invoices without a won deal leave
  "billed and due"; cash on void or unissued invoices leaves "collected".
- **Point in time narrowed to what it can prove.** Statuses are read as exported (ADR-012). The known
  limits are stated in the spec and in every report: status at export, calendar-month matching, one
  invoice per period, and R4 counting cash in the invoice currency only.
- **README provenance of the blind set corrected.** The exact specification the author received is kept in
  `docs/provenance/`, and a test checks it against the history. The text now states what the history proves
  and what it does not.
- **Viewer.** It labels `paid_in_other_currency` and shows the converted cash and the amount still owed. The
  banner, the Close button and every known limit are translated into French.

### Changed (step 7, part B: rules v2, after the independent review)
These change results, so the first blind benchmark (29 of 29, scored before the change) no longer
applies. It stays in the Git history, and a new blind set was written for the new rules (see README).
- **Point in time:** invoices, cash and wins dated after `as_of_date` are left out and counted in
  `data_checks.point_in_time`.
- **R9 Billing gap (new):** won deals whose billing stopped, skipped a period or missed an annual
  renewal; every unbilled due period is priced.
- **R1** prices every due period, not only the first.
- **R4** works from the due date and the cash received: an `open` invoice past due is caught, and
  partial payments are netted.
- **R5** converts cash received in another currency (`paid_in_other_currency`, `partial`).
- **R2** reports an invoice with no won deal behind it (`no_billing_obligation`).
- **R7** reports cash on a void invoice, or on an invoice not issued yet.
- **Exposure:** every finding is classed as `revenue_leakage`, `customer_liability`, `to_verify`,
  `collections`, `unapplied_cash` or `duplicate_billing`, and the KPIs total each one separately.
  Revenue leakage no longer includes overpayments, overbilling or pending cash.
- **Billed ARR** counts an invoice only while its billing period is still running.
- The development set has 13 new scenarios and 3 new decoys.
- **Blind set v2:** written by an independent author from `contracts/README.md` only, committed
  before the engine ran on it (`9a6444f`), and scored once: 58 of 58 findings, amounts exact to the
  cent, 0 of 25 decoys fired. Its generator is kept as written: excluded from lint, and pinned by a test.
- `contracts/README.md` states eight clarifications the blind-set author raised; the engine already
  behaved that way.

### Fixed (step 7, independent review)
- A valid dataset in one currency no longer crashes: rates are required, and used, only for the
  currencies the data contains (was `RRG-E900` on an EUR-only file).
- `--redact-pii` now also pseudonymizes the cell values listed in a blocked report.
- The `.sha256` file next to a report gets the same path checks as the report (a symbolic link
  there could write outside the working directory); outputs inside the data folder, `contracts/`
  or `engine/` are refused (`RRG-E016`).
- Reports and checksums are written as bytes with LF endings, and `.gitattributes` pins LF, so
  reports are byte-identical on Windows and macOS; CI now proves it on both.
- Numbers and dates accept ASCII digits only, with no trailing newline and no negative zero.
- An R8 duplicate copy is no longer also reported by R2, as `contracts/README.md` specified.
- Consolidated at-risk totals are now the sum of the findings' own EUR amounts, so the register
  adds up to the headline to the cent (demo: leakage 96,626.68 EUR instead of 96,626.70).
- Policy values are written in fixed-point notation.
- The release job that can write no longer installs development tools.

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- "Tamper-evident" claim corrected: the seal is an unkeyed hash that catches accidents; the proof
  of authenticity is a rerun on the hashed inputs (threat T4 residual risk raised to Medium).

### Added (step 6, documentation)
- `docs/architecture.md`: context, components, the 13 engineering dimensions with the decision,
  evidence and stage of each, and 11 decision records (ADR-001 to ADR-011). Tests check that every
  dimension is present and that every cited test, path and count is real.
- README rewritten for a five-minute review, with a screenshot of the demo. Every figure, the
  example finding and the benchmark table are generated by `tools/readme_figures.py` and checked
  by a test; local links are checked too.

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- Development tools updated (pytest 9.2.0, ruff 0.17.6, mypy 2.4.1, coverage 7.17.5, pyyaml 6.0.4).
- R3 and R6 evidence values now round with an explicit `ROUND_HALF_UP`, like every other amount;
  a test enforces it. No finding or figure changed on either dataset.

### Added (step 5, operations)
- Error-code catalogue (`engine/errors.py`, `docs/error-codes.md`): every failure carries a stable
  `RRG-E…` code; new exit code `3` for internal or configuration errors. Argument errors no longer
  exit from inside argparse; they are logged with `RRG-E001`.
- Structured logs: `--log-format json` (one event per line, allow-listed fields only). Validation
  anomalies are logged by location, never by value; OS errors by class, never by path.
- `ops/integrity.py` and `make integrity`: checksum, seal and drift of the demo files, and with
  `--base-url` the deployed files and security headers. Network use is confined to this module.
- `.github/workflows/integrity.yml`: daily check; a failure opens or updates one issue.
- `docs/runbook.md`: response per error code, rollback, incidents, recovery objectives and drills.

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- Validation anomalies printed on the terminal no longer repeat the offending value (it may be
  personal data); the value stays in the report.

### Fixed
- CI: `pyyaml` was imported by `tests/test_workflows.py` but missing from `requirements-dev.txt`;
  the first GitHub run failed at test collection. Pinned it, and added a test that fails whenever
  a third-party import is not pinned (and that the engine stays stdlib-only).

### Added
- `LICENSE` (PolyForm Noncommercial 1.0.0, verbatim) and `NOTICE`.
- `Makefile` with one target per verification gate and `make verify`.
- `CHANGELOG.md`, `.editorconfig`, complete `pyproject.toml` metadata.

- `ruff` (lint, security and format rules) and `mypy --strict` gates, both at zero findings.
- `tests/test_invariants.py`: row-order invariance, independence from unrelated deals, threshold
  monotonicity, positivity and conservation of totals.
- `tests/test_generators.py`: committed datasets must equal generator output byte for byte.

- `SECURITY.md`: private vulnerability reporting, response targets, scope, safe harbour.
- `docs/threat-model.md`: STRIDE threat model, 21 threats, each control tied to an existing test
  (enforced by `tests/test_repository.py`).
- `ui/vercel.json`: HTTP security headers for the hosted demo (CSP with `frame-ancestors 'none'`,
  HSTS, nosniff, referrer and permissions policies, cross-origin isolation, cache rules) and
  `tests/test_security_headers.py`.
- `tools/serve_ui.py` and `make serve`: local server applying the exact hosted headers; used to
  verify in Chrome that injected scripts, cross-origin requests and framing are blocked.

- CI (`.github/workflows/ci.yml`): `make verify` on Python 3.11, 3.12 and 3.13; branch coverage
  gate (>= 95 %); byte-identical reports across the three interpreters.
- CodeQL (security-extended; Python, JavaScript, Actions), OpenSSF Scorecard and a release workflow
  (verify, source archive, checksums, SPDX SBOM, Sigstore-signed build provenance). Code scanning,
  Scorecard and attestations activate when the repository is public.
- Every Action pinned to a full commit SHA resolved from its source repository; Dependabot for
  Actions and development tools; `requirements-dev.txt` with exact versions.
- `tests/test_workflows.py` (pinning, permissions, triggers, timeouts, credentials, script
  injection), `tests/test_benchmark.py` and tests for remaining failure paths: engine statement
  coverage 94.3 % -> 99.6 %.

### Fixed
- The installers and launchers skip a recent Python whose `pyexpat` does not load, and look for another. Found on the first real Mac:
  Homebrew's Python 3.13 no longer matched the system library.

### Changed
- `.gitignore` now excludes tool caches, build output and secret files (salts, `.env`).
- Schema validation split into one parser per column type and a row checker (no behaviour change).
- Generators split into one scenario function per rule; output unchanged byte for byte.
- A too-short PII salt now raises a dedicated usage error instead of a path error (same exit code).

### Removed
- An identity conversion parameter in KPI presentation that had no effect.

## [0.3.0] - 2026-11-30

### Added
- Rules R6 (FX rate discrepancy), R7 (unapplied cash) and R8 (duplicate invoice).
- `fx_rates.csv` contract, EUR reporting amounts and consolidated KPIs.
- Independent blind validation set (`tools/generate_blind_test.py`) and `engine/benchmark.py`.
- Input hardening (size and row limits, symlinks, formula-safe text, FX coverage), SHA-256 audit
  trail with a sealed report, `--redact-pii`, formula-safe CSV export, CLI path guard.
- `ETHICS.md` and a static bilingual (EN/FR) viewer with a strict Content-Security-Policy.

## [0.2.0] - 2026-11-30

### Added
- Engine: blocking schema validation, rules R1 to R5, per-currency KPIs, deterministic `run.json`, CLI.

## [0.1.0] - 2026-11-30

### Added
- Repository structure, data contracts for the four inputs, deterministic synthetic sample with
  planted leaks and decoys.
