# RevOps Reconciliation Gate

[![CI](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/ci.yml)
[![Demo integrity](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/integrity.yml/badge.svg?branch=main)](https://github.com/mae2014/revops-reconciliation-gate/actions/workflows/integrity.yml)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)

A deterministic control engine that compares what was **signed** (CRM), what was **billed** and
what was **collected** (bank). It prices every difference and attaches the evidence. Built for
revenue operations, billing support and finance operations reviews.

> **`amount_at_risk` is an exposure to verify, not a confirmed accounting loss.** No finding is
> an accusation against a person, a customer or a team. See [ETHICS.md](ETHICS.md).

![Overview of the demo run: contracted, billed and collected amounts in EUR, USD and GBP](docs/images/overview.png)

<!-- figures:facts -->
- Blind benchmark: **29 of 29** planted leaks found, **0** false positive, **29 of 29** amounts exact to the cent, **0 of 13** decoys fired.
- Demo run (2026-11-30): **24** findings, **96,626.68 EUR** of revenue leakage to verify.
- **24** threats modelled, each tied to the test that proves its control; **18** stable error codes, each with a runbook response.
<!-- /figures:facts -->

Every figure in this README is generated from the files it describes and checked by a test
(`tools/readme_figures.py`). CI runs 287 tests on every pull request, on three Python versions.

## Review it in five minutes

1. **Run it.** The engine needs Python 3.11 or later and nothing else:
   ```bash
   git clone https://github.com/mae2014/revops-reconciliation-gate && cd revops-reconciliation-gate
   python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
   ```
2. **See it.** Run `make serve`, then open http://127.0.0.1:8000/?sample. The local server applies the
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
| R1 Unbilled won deal | Signed deal with no invoice after the allowed delay | Billing Lead |
| R2 Contract-to-invoice mismatch | Invoice amount or currency different from the contract | Billing Lead |
| R3 Unauthorized discount | Discount above the cap without an approved exception | VP Sales |
| R4 Failed payment and dunning | Failed or past-due invoices, as a prioritized queue | Billing Support |
| R5 Invoice-to-cash gap | Invoice marked paid whose cash does not match | AR / Billing Ops |
| R6 FX rate discrepancy | Cash converted at an implicit rate away from the reference rate | Treasury |
| R7 Unapplied cash | Cash received with no invoice attached | AR / Billing Ops |
| R8 Duplicate invoice | Same deal, period and amount billed twice | Billing Lead |

Each finding carries the following fields:

- `amount_at_risk`, in the contract currency and in EUR;
- a `severity`;
- the accountable `owner`, a function rather than a person;
- the `evidence`: the values compared, plus the file, key and CSV line of every source row;
- a `recommended_action`.

Thresholds come from `revops_policy.csv`, not from code. Full definitions are in
[contracts/README.md](contracts/README.md). This finding comes from the demo run:

<!-- figures:finding -->
```json
{
  "rule_id": "R5_INVOICE_CASH_GAP",
  "entity_type": "invoice",
  "entity_id": "INV-10079",
  "deal_id": "D-1054",
  "account_name": "Basil Kitchens SAS",
  "owner": "AR / Billing Ops",
  "account_executive": "A. Kamau",
  "severity": "High",
  "amount_at_risk": "19440.00",
  "currency": "EUR",
  "amount_at_risk_reporting_eur": "19440.00",
  "evidence": {
    "compared": {
      "situation": "no_cash",
      "invoice_total": "19440.00",
      "settled_cash": "0.00",
      "pending_cash": "0.00",
      "gap": "19440.00",
      "reversed_cash": "0.00",
      "ignored_other_currency_movements": 0,
      "amount_tolerance": "0.01"
    },
    "sources": [
      {
        "file": "billing_invoices.csv",
        "key": "INV-10079",
        "line": 80
      }
    ]
  },
  "recommended_action": "Reopen the invoice and trace the payment with the bank; chase the customer if none."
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
  V -- valid --> R["rules/ R1–R8<br/>Decimal only"]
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
64 deals, 91 invoices, 56 settlements, 244 daily FX rates. Data checks: 5 of 5 passed.
24 findings: 12 High, 8 Medium, 4 Low.

| Figure | EUR | USD | GBP | Consolidated EUR |
| --- | ---: | ---: | ---: | ---: |
| Contracted ARR | 647,640.00 | 340,719.96 | 253,920.00 | 1,262,717.59 |
| Billed ARR | 594,240.00 | 261,939.96 | 233,760.00 | 1,112,497.82 |
| ARR not billed | 53,400.00 | 78,780.00 | 20,160.00 | 150,219.77 |
| Net collection rate | 90.34 % | 80.31 % | 83.72 % | 87.31 % |
| Revenue leakage to verify (R1, R2, R3, R5, R6) | 57,600.00 | 17,564.44 | 19,305.00 | 96,626.68 |
| Collections at risk (R4) | 12,672.00 | 10,880.00 | 9,216.00 | 33,617.34 |
| Unapplied cash (R7) | 1,476.00 | 85.00 | 0.00 | 1,554.85 |
| Duplicate billing exposure (R8) | 1,536.00 | 0.00 | 0.00 | 1,536.00 |

Consolidation uses the 2026-11-30 closing rates of `fx_rates.csv` (synthetic).
<!-- /figures:results -->

## Benchmark

The engine runs without the answers. `engine/benchmark.py` then compares its findings with
`expected_findings.csv`. To pass, recall must be at least 95 %, precision 100 %, and no decoy may fire.

<!-- figures:benchmark -->
| Set | Built by | Recall | Precision | Severity | Amounts exact | EUR gap | Decoys fired |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample_data` (development) | `tools/generate_sample_data.py` | 24 / 24 | 24 / 24 | 24 / 24 | 24 / 24 | 0.00 | 0 / 13 |
| `blind_test_data` (validation) | `tools/generate_blind_test.py` | 29 / 29 | 29 / 29 | 29 / 29 | 29 / 29 | 0.00 | 0 / 13 |
<!-- /figures:benchmark -->

The blind set comes from a separate generator, written from the specification only. It uses another as-of date
(2026-12-31) and other thresholds:

- a discount cap of 12 % without approval;
- 5 days allowed between close and first invoice;
- dunning escalation after 3 failed attempts or 10 days past due;
- an FX tolerance of 1.50 %.

It also contains cases absent from the sample: USD paid in GBP, a favourable FX deviation, triplicate invoices,
a partial payment plus a reversal, and mixed settled and pending cover. It was scored once, and no rule was changed after.

**This score has a limit.** The same project wrote the rules and both generators. A perfect score shows that the
engine implements its specification exactly. It does not prove coverage of real-world leakage patterns
that the specification does not describe.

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
engine/           validation, rules R1–R8, KPIs, report, audit, CLI, benchmark, error codes, logs
ops/              integrity check of the demo (repository and deployed site)
docs/             architecture, threat model, runbook, error codes
sample_data/      development set + expected_findings.csv + manifest.json
blind_test_data/  blind validation set (independent generator)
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
