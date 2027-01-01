# Architecture

This page explains how the RevOps Reconciliation Gate is built, why, and what is deliberately left
out. It is written for a reviewer who wants to judge the engineering in a few minutes and then check
any claim in the code. Every control named here is tied to a test, a workflow or a document.

## 1. Context

A revenue team holds three versions of the same money:

- what was **signed**, in the CRM;
- what was **billed**, in the billing system;
- what was **collected**, at the bank.

Leaks hide in the gaps between them: an invoice never sent, a discount nobody approved, cash that
never arrived, or arrived in the wrong currency. The engine reads one export of each, plus a
policy file and FX rates. It reports every difference with its amount, owner and evidence.

The system has no accounts and no shared state. It has three moving parts:

| Part | What it is | Runs on |
| --- | --- | --- |
| Engine (`engine/`) | Python command-line tool: CSV files in, sealed JSON report out | The reviewer's machine or CI |
| Demo (`ui/`) | Static viewer of a sealed report built from synthetic data | A CDN (Vercel), from version 1.0.0 |
| Installed application (`local_app/`, candidate) | One page on the client's computer over the three-table control, see [local-app.md](local-app.md) | The client's machine, `127.0.0.1` only |

`ops/` holds the integrity check that watches the demo; `tools/` holds the data generators and
local helpers.

## 2. Components and data flow

```mermaid
flowchart LR
  CSV[(5 CSV exports)] --> S[schema.py<br/>contracts, limits]
  S -- anomaly --> B[blocked report<br/>RRG-E100]
  S -- valid --> R[rules R1–R9]
  R --> K[kpis.py]
  R --> P[report.py]
  K --> P
  P --> A[audit.py<br/>hashes, seal, PII]
  A --> J[(run.json + .sha256)]
  J --> UI[ui/ viewer]
  J --> I[ops/integrity.py<br/>daily]
```

| Module | Responsibility | Never does |
| --- | --- | --- |
| `schema.py` | Applies the `contracts/` to each file: types, required values, keys, formula prefixes, size and row limits, FX coverage | Repair or guess a value |
| `rules/r1–r9` | One control each, on the books as they stood on `as_of`, with thresholds from `revops_policy.csv`; each finding carries its exposure | Read a file, or use `float` |
| `kpis.py` | ARR, billing and collection figures per currency, then consolidated in EUR at the closing rate | Mix currencies before conversion |
| `report.py` | Assembles and sorts the findings, adds the banner and limits | Add a timestamp |
| `audit.py` | Computes SHA-256 hashes, seals the report, pseudonymizes PII, exports a formula-safe CSV | Write the salt |
| `cli.py`, `events.py`, `errors.py` | Arguments, exit codes, structured logs, error catalogue | Log an input value or an absolute path |
| `benchmark.py` | Scores a run against labelled answers, after the run | Influence the run |
| `ops/integrity.py` | Checks that the demo matches the engine and the live site matches the repository | Write a file, follow a redirect |

## 3. The 13 dimensions

Thirteen dimensions cover what it takes to run software well, from the screen to recovery. Each
row states the decision taken for v1, where to check it, and its status. A dimension that does not
apply to a local tool with a static demo says so, with the reason and when it would start to apply.

| # | Dimension | Decision for v1 | Evidence | Status |
| --- | --- | --- | --- | --- |
| 1 | Front-end | Static viewer: no framework, no build step, no external request; three self-hosted fonts (Urbanist, Geist, Geist Mono, SIL OFL), amounts in Geist Mono with tabular figures. Values are rendered with `textContent` only. The report stays in memory with a *Clear session* button. EN/FR, five views, mobile layout. Look and motion follow `docs/design-system.md` (the CIO Control grammar: one arrival sequence, no figure ever animates); totals and shares are computed from exact cents | `ui/`, `tests/test_ui.py` | In place |
| 2 | API and back-end logic | No public API; the installed application has a local one, closed to other machines and pages (ADR-014). The engine is a command-line program with a stable contract: arguments, exit codes `0`–`3`, `RRG-E…` codes and a versioned JSON report | `engine/cli.py`, `docs/error-codes.md` | In place |
| 3 | Database and storage | No database. The installed application keeps one settings file, without any finding. Inputs are read-only CSV, the output is a file and Git is the system of record. Data contracts play the role of a schema | `contracts/`, ADR-003 | In place |
| 4 | Authentication and permissions | No accounts in v1 (ADR-005). On the code side: least-privilege GitHub app limited to this repository, read-only workflow tokens, one job allowed to write issues, two-factor authentication on the author's accounts | `test_workflows.py`, threat model §4 | In place |
| 5 | Hosting and deployment | Static files on Vercel with the root directory `ui/`, headers declared in `ui/vercel.json` and tested locally with the same parser | `ui/vercel.json`, `ops/headers.py` | At first deployment |
| 6 | Cloud and compute | No server and no function: the CDN serves files and the reviewer's machine runs the engine. Nothing to size or to bill | ADR-005 | Not applicable in v1 |
| 7 | CI/CD and version control | Pull requests only. CI runs lint, `mypy --strict`, tests on Python 3.11–3.13, 95 % branch coverage, byte-identical reports across Python versions and on Windows and macOS, CodeQL and Scorecard. Actions are pinned by SHA, and releases carry an SBOM and provenance | `.github/workflows/`, `tests/test_workflows.py` | In place; branch protection once public |
| 8 | Security and RLS | STRIDE threat model with 28 threats, each tied to a test. Fail-closed validation, path confinement, formula-injection defence, strict CSP, sealed reports and pseudonymization. Row-level security does not apply: there is no shared database and no tenant | `docs/threat-model.md` | In place |
| 9 | Rate limiting | Nothing to limit: there is no endpoint, and the CDN absorbs traffic to static files. The engine bounds its own inputs (50 MB, 250,000 rows) and the integrity check bounds its reads (5 MB, 15 s) | `schema.py`, `ops/integrity.py` | Not applicable in v1 |
| 10 | Caching and CDN | `no-cache` on HTML, JSON and checksum files, so a report is never stale. One hour with revalidation on JS, CSS and SVG. HSTS for two years | `tests/test_security_headers.py` | In place |
| 11 | Load balancing and scaling | Handled by the CDN for the demo. The engine is single-process and linear in rows: the 64-deal sample runs in milliseconds, and the input limits cap the worst case | `make determinism` | Not applicable in v1 |
| 12 | Error tracking and logs | 18 stable error codes, each with a runbook response. JSON logs use an allow-list of fields with no input value, salt or absolute path | `engine/events.py`, `tests/test_operations.py` | In place |
| 13 | Availability and recovery | Git is the only source of truth: RPO zero, and every demo file can be regenerated byte for byte. The daily integrity check opens an issue on failure. The target RTO of 15 minutes is to be measured by the rollback drill | `docs/runbook.md`, `.github/workflows/integrity.yml` | In place; rollback drill at first deployment |

## 4. Decision records

Each record states the decision, why it was taken, and what it costs.

### ADR-001: Standard library only for the engine

- **Status:** accepted.
- **Decision:** the engine and `ops/` import only the Python standard library. Development tools are pinned
  in `requirements-dev.txt`.
- **Why:** a control tool is easier to audit when its whole code is in the repository. It installs anywhere
  without a supply-chain risk, and it runs on a reviewer's laptop in one command.
- **Cost:** no dataframe library and no ready-made validation framework. Parsing and checks are written by
  hand, so they need more tests.
- **Enforced by:** `test_repository.py::test_every_third_party_import_is_pinned_in_dev_requirements`.

### ADR-002: `Decimal` for every amount, rate and percentage

- **Status:** accepted.
- **Decision:** money is `decimal.Decimal` from parsing to output, written to JSON as strings with explicit
  rounding (`ROUND_HALF_UP`).
- **Why:** binary floating point cannot represent most cents exactly, and an error of one cent breaks
  reconciliation.
- **Cost:** more verbose arithmetic.
- **Enforced by:** `test_integration.py::test_engine_source_never_uses_float_and_only_benchmark_reads_labels`
  and `allow_nan=False` on output.

### ADR-003: Fail closed on any input anomaly

- **Status:** accepted.
- **Decision:** one anomaly blocks the whole run. The report then lists every anomaly and contains no finding.
- **Why:** a partial report on bad data is worse than none, because it looks complete. Listing every
  anomaly at once lets the data owner fix the export in one pass.
- **Cost:** a single bad row stops everything. This is intended, and the anomaly list makes the fix fast.

### ADR-004: Determinism and sealing instead of timestamps and signatures

- **Status:** accepted.
- **Decision:** the report has no timestamp and no randomness, output is sorted, and line endings are
  pinned to LF on every platform. The engine records the SHA-256 of every input, contract and source
  file, seals the report body, and writes a `.sha256` file.
- **Why:** anyone can rerun the engine and get the same bytes, which proves the result without trusting
  the author.
- **Cost:** the seal is an unkeyed hash. It catches accidental corruption, but anyone who edits a report
  can recompute it, so it proves neither integrity against a deliberate edit nor identity. The proof is
  the rerun. Signing release artifacts is planned. Signing
  each report is out of scope for v1.

### ADR-005: A static demo with no back end

- **Status:** accepted.
- **Decision:** the public demo is static files showing a report built from synthetic data. A visitor can
  load their own `run.json`, which stays in browser memory.
- **Why:** with no server, accounts or database, there is nothing to breach, scale or patch. No real data
  ever leaves the user's machine.
- **Cost:** no collaboration or history. A hosted multi-user version would need authentication,
  tenant isolation (row-level security), an API with rate limits and audit logs. That is a different
  product, to be designed from its own threat model.

### ADR-006: Thresholds in data, not in code

- **Status:** accepted.
- **Decision:** every threshold lives in `revops_policy.csv`, with its unit and its owner, and is validated
  like any other input.
- **Why:** a finance team changes a policy without a code release, and the policy in force is part of
  the evidence.
- **Proven by:** the blind benchmark, which runs other thresholds without any code change.

### ADR-007: Owners are functions, not people

- **Status:** accepted.
- **Decision:** each finding is assigned to a role, such as Billing Lead or Treasury. The account executive
  is reported separately and can be pseudonymized.
- **Why:** a finding is an exposure to verify, not an accusation. Routing to functions avoids naming and
  blaming individuals. See `ETHICS.md`.

### ADR-008: Network access confined to `ops/`

- **Status:** accepted.
- **Decision:** the engine never opens a connection. Only `ops/integrity.py` makes HTTP requests: HTTPS
  only, read-only, no redirects, capped responses.
- **Why:** a tool that handles financial exports should be safe to run on a machine that holds them.
- **Enforced by:** `test_security_and_ethics.py::test_engine_makes_no_network_import` and
  `test_operations.py::test_network_access_is_confined_to_the_integrity_check`.

### ADR-009: Every change through a pull request with green CI

- **Status:** accepted.
- **Decision:** a single writer, Claude, under the author's direction, works on branches and merges only
  after CI passes. Other reviewers, human or AI, read without writing.
- **Why:** one clear author of record, and every change verified before it reaches `main`.
- **Cost:** while the repository is private, GitHub Free cannot enforce this rule. Branch protection is
  switched on at publication.

### ADR-010: The benchmark is honest about its own limit

- **Status:** accepted.
- **Decision:** an independent author writes the blind set from the written specification only, with
  other dates and thresholds. It never sees the engine. The data is committed before the engine runs on it
  and is scored once. When the rules change, a new blind set is written, and the old score is retired
  rather than re-labelled.
- **Why:** a perfect score on self-made data proves conformance to the specification, not real-world
  coverage. Saying so is part of the result.

### ADR-011: PolyForm Noncommercial license

- **Status:** accepted.
- **Decision:** the source is public and free for any noncommercial use. Commercial use needs the author's
  written permission.
- **Why:** the repository is a portfolio piece. Reading, running and studying it should be easy, and its
  commercial value stays with the author.

### ADR-012: Point in time on the reference date

- **Status:** accepted.
- **Decision:** a run uses the rows as they stood on `as_of_date`. Invoices issued after it, cash
  settled after it and deals won after it are left out of every rule and KPI. The report counts them
  in `data_checks.point_in_time`.
- **Why:** an export always carries a few rows dated after the period being reviewed. Without the cut,
  an invoice issued on 3 December hides a deal left unbilled in November.
- **Limit:** statuses are read as exported, and the cut cannot undo them. Run on an export taken on
  `as_of_date`. A later export run on an earlier date mixes old dates with new statuses: an invoice paid
  in December shows as `paid` with no cash in November. The spec and the report's `known_limits` state
  this.

### ADR-013: Every finding has an exposure, and exposures are never added together

- **Status:** accepted.
- **Decision:** each finding says which way the money goes:
  - `revenue_leakage`: money the company should have billed or collected;
  - `customer_liability`: money it may owe back;
  - `to_verify`: incomplete, with the direction not known yet;
  - `collections`, `unapplied_cash` and `duplicate_billing`.

  Each exposure has its own KPI.
- **Why:** adding an overpayment by a customer to unbilled revenue overstates leakage and hides a
  refund the company owes. A finance reader needs the direction before the amount.
- **Cost:** the headline "revenue leakage" figure is lower than the sum of all findings. The other
  exposures are shown next to it, so nothing is hidden.

### ADR-014: The installed application is a local page, without a framework or a packaged runtime

- **Status:** accepted.
- **Decision:** the three-table control is shown by a small server of the standard library, on `127.0.0.1`, in the person's own
  browser. An installer copies it into the person's account and creates an icon. It needs Python 3.11 or later.
- **Why:** the files must not leave the computer, and a page on a web host cannot follow a folder. It reuses the grammar of the viewer
  and adds no dependency. A packaged desktop shell would bring a browser engine to update and two signing certificates to pay for
  before anyone has tried the tool.
- **Cost:** the person installs Python once, and the system asks for a confirmation because nothing is signed. A signed package comes
  when a pilot shows that this stops people.

## 5. Known limits and next steps

- **Rule limits,** listed in [contracts/README.md](../contracts/README.md#known-limits) and in every report:
  - statuses are read as exported;
  - periods are matched by calendar month;
  - one invoice bills one period;
  - R4 counts cash in the invoice currency only.
- **Contract end dates:** the CRM export has no end date, so a won contract is expected to bill until
  the reference date. A customer who churned without the CRM being updated shows as a billing gap
  (R9). That is a real control finding, but it needs a human check.
- **Real data:** all data is synthetic. A first pilot on a real export will expose formats and edge
  cases the contracts do not yet describe.
- **Dependencies:** development tools are pinned, but their own dependencies are not yet locked with hashes.
  A hash-locked file is the next supply-chain step.
- **Measured objectives:** the recovery time and the live-site checks are proven locally only until the
  first deployment and rollback drill (step 8).
- **Hosted version:** see ADR-005 for what it would require.
