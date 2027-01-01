# RevOps Reconciliation Gate

[![CI](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/ci.yml)
[![Demo integrity](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/integrity.yml/badge.svg?branch=main)](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/integrity.yml)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)

A deterministic control engine that compares what was **signed** (CRM), what was **billed** and
what was **collected** (bank). It prices every difference and attaches the evidence. Built for
revenue operations, billing support and finance operations reviews.

> **`amount_at_risk` is an exposure to verify, not a confirmed accounting loss.** No finding is
> an accusation against a person, a customer or a team. See [ETHICS.md](ETHICS.md).

**Live demo: [revops-reconciliation-gate-ui.vercel.app](https://revops-reconciliation-gate-ui.vercel.app/?sample)**
(synthetic data, runs entirely in your browser; its files and security headers are checked against
this repository every day).

![Overview of the demo run: the attention panel with the exposure to review and the largest items, the figures row, exposure by type and where the money stops](docs/images/overview.png)

<!-- figures:facts -->
- Blind benchmark: **58 of 58** planted leaks found, **0** false positive, **58 of 58** amounts exact to the cent, **0 of 25** decoys fired.
- Demo run (2026-11-30): **34** findings, **104,117.74 EUR** of revenue leakage to verify.
- **28** threats modelled, each tied to the test that proves its control; **18** stable error codes, each with a runbook response.
<!-- /figures:facts -->

**What the demo run shows** (synthetic data: these readings demonstrate the engine, not a real company):

<!-- figures:insights -->
1. **76.1 % of the revenue leakage sits at the two ends of the chain:** deals never invoiced (R1) and invoices marked paid without the cash (R5).
2. **Billing that silently stopped adds 10,172.06 EUR (9.8 %).** That is leakage the first version of the rules could not see: R9 was added after the independent review.
3. **6,676.73 EUR is kept out of the leakage figure.** Money possibly owed back to customers and reconciliations still to complete are reported next to it, never added to it.
<!-- /figures:insights -->

Every figure in this README is generated from the files it describes and checked by a test
(`tools/readme_figures.py`). CI runs 943 tests on every pull request, on three Python versions.
The [browser checks](docs/viewer-acceptance.md#9-browser-tests) run separately.

## Review it in five minutes

1. **Run it.** The engine needs Python 3.11 or later and nothing else:
   ```bash
   git clone https://github.com/mae2014/revops-reconciliation-gate && cd revops-reconciliation-gate
   python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
   ```
2. **See it** [online](https://revops-reconciliation-gate-ui.vercel.app/?sample), or run `make serve` and open
   http://127.0.0.1:8000/?sample. The local server applies the
   security headers declared for the hosted demo in `ui/vercel.json`.
3. **Check one finding.** Each finding states what was compared and points to the exact CSV line
   (example below).
4. **Check the score.** Run `python -m engine.benchmark --data blind_test_data`, which scores the engine on a dataset
   it was never tuned on.
5. **Check the engineering.** Run `make verify` (after `pip install -r requirements-dev.txt`). It runs lint,
   strict typing, every test, both benchmarks, a determinism check and demo integrity. Then read
   [docs/architecture.md](docs/architecture.md) for the design decisions.

## What it checks

| Rule | Finds | Owner |
| --- | --- | --- |
| R1 Unbilled won deal | Signed deal never invoiced; every due period is priced | Billing Lead |
| R2 Contract-to-invoice mismatch | Invoice amount or currency different from the contract, or an invoice with no won deal behind it | Billing Lead |
| R3 Unauthorized discount | Discount above the cap without an approved exception | VP Sales |
| R4 Failed payment and dunning | Unpaid invoices that failed, are flagged past due, or are still open after their due date, net of partial payments | Billing Support |
| R5 Invoice-to-cash gap | Invoice marked paid whose cash does not match, including cash paid in another currency | AR / Billing Ops |
| R6 FX rate discrepancy | Cash converted at an implicit rate away from the reference rate | Treasury |
| R7 Unapplied cash | Cash received with no valid invoice attached | AR / Billing Ops |
| R8 Duplicate invoice | Same deal, period and amount billed twice | Billing Lead |
| R9 Billing gap | Billing that stopped, skipped a month or missed an annual renewal | Billing Lead |

Each finding carries the following fields:

- `amount_at_risk`, in the currency of the document it is about (contract, invoice or bank movement), and
  in EUR;
- a `severity`;
- the accountable `owner`, a function rather than a person;
- the `evidence`: the values compared, plus the file, key and CSV line of every source row;
- an `exposure`: which way the money goes (`revenue_leakage`, `customer_liability`, `to_verify`,
  `collections`, `unapplied_cash` or `duplicate_billing`). Money owed to the company is never added
  to money it may owe;
- a `recommended_action`.

Run it on an export taken on the reference date. Invoices, cash and wins dated after that date
are left out and counted in the report. Statuses are read as exported. That limit and the others are
listed in [contracts/README.md](contracts/README.md#known-limits) and in every report.

Thresholds come from `revops_policy.csv`, not from code. Full definitions are in
[contracts/README.md](contracts/README.md). This finding comes from the demo run:

<!-- figures:finding -->
```json
{
  "rule_id": "R9_BILLING_GAP",
  "entity_type": "deal",
  "entity_id": "D-1072",
  "deal_id": "D-1072",
  "account_name": "Elder Archives Ltd",
  "owner": "Billing Lead",
  "account_executive": "A. Kamau",
  "severity": "High",
  "amount_at_risk": "6000.00",
  "currency": "GBP",
  "amount_at_risk_reporting_eur": "7065.47",
  "exposure": "revenue_leakage",
  "evidence": {
    "compared": {
      "close_date": "2025-11-20",
      "as_of_date": "2026-11-30",
      "billing_cycle": "annual",
      "due_periods": 2,
      "billed_periods": 1,
      "unbilled_periods": 1,
      "unbilled_period_starts": [
        "2026-11-20"
      ],
      "amount_per_period": "6000.00",
      "max_days_close_to_invoice": 3
    },
    "sources": [
      {
        "file": "crm_deals.csv",
        "key": "D-1072",
        "line": 68
      },
      {
        "file": "billing_invoices.csv",
        "key": "INV-10096",
        "line": 97
      }
    ]
  },
  "recommended_action": "Invoice the 1 unbilled period(s) of D-1072, or record the cancellation or pause in the CRM."
}
```
<!-- /figures:finding -->

## How it works

```mermaid
flowchart LR
  subgraph Inputs["5 CSV inputs (read-only)"]
    A[crm_deals] --- B[billing_invoices] --- C[bank_settlements] --- D[revops_policy] --- E[fx_rates]
  end
  Inputs --> V{"schema.py<br/>contracts, limits, FX coverage"}
  V -- any anomaly --> X["run.json status=blocked<br/>full anomaly list, no rule run"]
  V -- valid --> R["rules/ R1–R9<br/>Decimal only"]
  R --> K["kpis.py<br/>per currency + EUR"]
  R --> P["report.py<br/>sorted findings"]
  K --> P
  P --> H["audit.py<br/>SHA-256, seal, --redact-pii"]
  H --> J[(run.json + .sha256)]
  J --> U["ui/ static viewer<br/>CSP, textContent only"]
  J --> CSV["--export-csv<br/>formula-safe"]
  L[(expected_findings.csv)] -.read only by.-> BM[benchmark.py]
  J -.-> BM
```

- **Fail closed.** One anomaly in the input files blocks the run. The report lists every anomaly by file, row and
  column, and no partial result is produced.
- **Exact and reproducible.** All money is `decimal.Decimal`, never `float`. The same inputs, date and code give a
  byte-identical `run.json`, verified in CI on Python 3.11, 3.12 and 3.13 and on Windows and macOS.
- **Verifiable by rerun.** The report records the SHA-256 of every input, contract and engine source file.
  Its body is sealed and a `.sha256` file covers the file as written, which catches accidental
  corruption. The seal is not a signature: the proof that a report is genuine is to rerun the
  engine on the hashed inputs and compare the bytes.
- **No dependency, no network.** The engine uses the standard library only and never opens a
  connection.

Design decisions, the 13 engineering dimensions and what is deliberately out of scope are covered in
[docs/architecture.md](docs/architecture.md).

## Run

```bash
python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json \
    --redact-pii --pii-salt-file salt.txt --export-csv output/findings.csv
python -m engine.cli ... --log-format json        # one JSON event per line on stderr
python -m engine.benchmark --data blind_test_data
make help                                         # every check, one command each
```

### With your own data

Double-click `OUVRIR-MAC.command` or `OUVRIR-WINDOWS.bat`, or run `python -m onboarding guide`. It shows an example, then
creates five files to fill in, or to replace with your exports. The step
converts French and US number and date formats, keeps your own references, explains every error and refuses any
value it would have to guess. It writes a one-page summary with the first five actions. Nothing leaves your
computer. Its messages and its [guide](docs/guide-vos-donnees.md) are in French; the rules it follows are in
[docs/onboarding.md](docs/onboarding.md).

**Installed application (candidate).** Double-click `INSTALLER-MAC.command` or `INSTALLER-WINDOWS.bat`. It creates an icon that opens
Gate on this computer only: choose a folder, confirm the columns once, see what to invoice and who may be reminded, in XAF, XOF, KES,
EUR, USD or GBP. It follows the files as they change. French only, tried on invented data only: [rules and limits](docs/local-app.md).

The same control on the command line, `python -m onboarding carnets FOLDER --date YYYY-MM-DD`, reads three hand-kept tables instead and says who
may be reminded: [guide in French](docs/guide-trois-tableaux.md), [rules](docs/onboarding-ledgers.md).

Exit codes:

- `0`: report written;
- `1`: inputs blocked by validation;
- `2`: usage error or unsafe path;
- `3`: internal or configuration error.

Every failure carries a stable code, listed in [docs/error-codes.md](docs/error-codes.md), with a
response in the [runbook](docs/runbook.md). Paths must stay inside the working directory.
`--redact-pii` pseudonymizes account and executive names with a salt that is never written out.
JSON logs never contain an input value, the salt or an absolute path.

## Results on the demo data (`sample_data/`, as of 2026-11-30)

<!-- figures:results -->
77 deals, 108 invoices, 70 settlements, 244 daily FX rates. Data checks: 5 of 5 passed.
34 findings: 18 High, 11 Medium, 5 Low.

| Figure | EUR | USD | GBP | Consolidated EUR |
| --- | ---: | ---: | ---: | ---: |
| Contracted ARR | 713,640.00 | 347,919.96 | 275,520.00 | 1,360,832.33 |
| Billed ARR | 631,440.00 | 269,139.96 | 249,360.00 | 1,174,747.09 |
| ARR not billed | 82,200.00 | 78,780.00 | 26,160.00 | 186,085.24 |
| Net collection rate | 89.59 % | 80.93 % | 84.26 % | 87.06 % |
| Revenue leakage to verify | 61,650.00 | 13,714.44 | 25,260.00 | 104,117.74 |
| Possibly owed to customers | 0.00 | 750.00 | 45.00 | 748.72 |
| Reconciliations to complete | 1,800.00 | 4,450.00 | 0.00 | 5,928.01 |
| Collections at risk (R4) | 13,512.00 | 10,880.00 | 9,716.00 | 35,046.13 |
| Unapplied cash (R7) | 1,476.00 | 85.00 | 360.00 | 1,978.78 |
| Duplicate billing exposure (R8) | 1,536.00 | 0.00 | 0.00 | 1,536.00 |

Consolidation uses the 2026-11-30 closing rates of `fx_rates.csv` (synthetic).
<!-- /figures:results -->

## Benchmark

The engine runs without the answers. `engine/benchmark.py` then compares its findings with
`expected_findings.csv`. To pass, recall must be at least 95 %, precision 100 %, and no decoy may fire.

<!-- figures:benchmark -->
| Set | Built by | Recall | Precision | Severity | Amounts exact | EUR gap | Decoys fired |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample_data` (development) | `tools/generate_sample_data.py` | 34 / 34 | 34 / 34 | 34 / 34 | 34 / 34 | 0.00 | 0 / 16 |
| `blind_test_data` (validation) | `tools/generate_blind_test.py` | 58 / 58 | 58 / 58 | 58 / 58 | 58 / 58 | 0.00 | 0 / 25 |
<!-- /figures:benchmark -->

**How the blind set was made.** An independent agent wrote `tools/generate_blind_test.py`. It received
the v2 specification and the contract files only. It never saw the engine, its tests or the development set,
it never ran the engine, and it computed every expected finding itself.

The set differs from the development set:

- **Another as-of date,** 2027-01-31, so the run crosses a year end and a 31-day month.
- **Every threshold different:** a discount cap of 18 %, 5 days to invoice a period, dunning escalation
  after 3 attempts or 10 days, a tolerance of 0.05 and an FX tolerance of 0.75 %.
- **Cases the development set does not have,** for example:
  - month-end and leap-day contracts;
  - amounts exactly at each tolerance;
  - triplicate invoices;
  - reversals;
  - cross rates between two non-EUR currencies;
  - rows dated after the as-of date.

**What the Git history proves, and what it does not.**

- **The order of events.** The v2 specification and engine were written first, but were not committed while
  the blind author worked. The blind data was then committed (`9a6444f`) and scored once, and the
  specification and engine followed in the next commit (`e765e9b`).
- **The exact copy the author received** is kept in
  [docs/provenance/blind-v2-spec.md](docs/provenance/blind-v2-spec.md). It is identical to `contracts/README.md`
  in `e765e9b`, except for the "Clarifications" paragraph that was written afterwards from the author's
  questions. A test checks this.
- **What the history proves:** the data existed before the engine commit.
- **What it does not prove:** that the engine was not edited between the scored run and its commit. Anyone
  can rerun the score on `e765e9b` or any later commit.

**After the score.** A second independent review found double counting between rules on the same invoice:

- a duplicate copy chased for payment;
- an invoice with no won deal reported in two opposite directions;
- the overbilled part of an invoice dunned.

These were fixed after the score. Neither benchmark has an invoice in two findings, so the fixes are not
covered by the blind set. Rerunning it gives the same 58 of 58.

**History.** The first version of the rules scored 29 of 29 on an earlier blind set. The independent review
then found real gaps: billing that stops after one invoice, look-ahead past the as-of date, R4 trusting the
status, and money owed back counted as leakage. The rules were changed, so that score no longer applies. The
earlier set and its score remain in the Git history.

**This score has limits.**
- The rules and the blind set come from the same written specification, and the agent is the same model family
  as the engine's author. A perfect score shows that the engine implements that specification exactly.
- It does not prove coverage of real-world leakage patterns that the specification does not describe. Only a
  pilot on real exports can show that.

## What the independent reviews found

Two independent reviews read the repository with no context and tried to break it. They found real
problems, and every one became a regression test that fails on the old code.

**First review:**

- **A missed leakage pattern.** Billing that stops after the first invoice produced no finding.
  Rule R9 was added for it.
- **A false headline figure.** Leakage added up money owed *to* customers, such as overpayments and
  overbilling. Every finding now carries an exposure, and each exposure is totalled on its own.
- **Look-ahead.** Invoices and cash dated after the reference date were treated as if they already existed.
- **A crash.** A valid dataset in a single currency stopped the engine instead of producing a report.
- **A privacy gap.** `--redact-pii` left names visible in the values of a blocked report.
- **An overstated claim.** The report was called "tamper-evident", but its seal can be recomputed by
  anyone. It is now described as a corruption check, and the proof is a rerun.

**Second review:**

- **Double counting.** The same invoice could be chased for payment and flagged as a duplicate, or
  reported in two opposite directions.
- **A denial of service.** A close date in year 1 made a run take hours. It now takes under a second.
- **Provenance.** The README described the blind benchmark's history more strongly than Git can
  prove. It now says exactly what the history shows.

The full list is in [CHANGELOG.md](CHANGELOG.md).

## Security and operations

- **Threat model:** STRIDE analysis, each control tied to the test that proves it. See [docs/threat-model.md](docs/threat-model.md).
- **Viewer:** strict Content-Security-Policy, values rendered as text only, report kept in memory only.
- **Inputs:** spreadsheet formulas rejected, sizes capped at 50 MB and 250,000 rows per file, paths
  confined to the working directory.
- **Supply chain:** every GitHub Action is pinned to a full commit SHA, workflows have read-only permissions,
  development tools are pinned by exact version (not yet hash-locked), and Dependabot keeps them up to date.
- **Operations:** a daily integrity check of the demo opens an issue on failure. See the [runbook](docs/runbook.md),
  which covers rollback and incidents.
- **Vulnerabilities:** report them privately, as described in [SECURITY.md](SECURITY.md).

## Repository layout

```
contracts/        5 CSV data contracts + README (semantics, rules, thresholds)
local_app/        the installed application: a page on the client's own computer, in French
onboarding/       from a client's exports to a first report, in French
engine/           validation, rules R1–R9, KPIs, report, audit, CLI, benchmark, error codes, logs
ops/              integrity check of the demo (repository and deployed site)
docs/             architecture, threat model, runbook, error codes
sample_data/      development set + expected_findings.csv + manifest.json
blind_test_data/  blind validation set (independent generator)
rrg_workspace/    next contract model, local candidate: billing and cash reviews, CFA francs
scenarios/        fictional Douala distributor with its answer key
specs/            specifications of rrg_workspace
tools/            data generators, local server, README figures
tests/            schema, rules, invariants, generators, integration, security, operations, UI
ui/               static viewer + demo run and benchmark files
```

## License

[PolyForm Noncommercial 1.0.0](LICENSE). The code is free to read, run, study and reuse for any
noncommercial purpose. Commercial use requires the author's written permission.
Required notice: see [NOTICE](NOTICE).

## Authorship

**Marie Védrine (Maé) Mpah Lolo** designed the specifications, architecture, data contracts, control design, security
model and governance. The implementation was produced with the help of AI coding agents, under her
direction.
