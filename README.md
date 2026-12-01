# RevOps Reconciliation Gate

A deterministic control engine that compares what was **signed** (CRM), what was **billed**
and what was **collected** (bank), and prices every difference with its evidence. Built for
revenue operations, billing support and finance operations reviews.

> **`amount_at_risk` is an exposure to verify, not a confirmed accounting loss.** No finding is
> an accusation against a person, a customer or a team. See [ETHICS.md](ETHICS.md).

**Status: hardening in progress (see CHANGELOG).** 260 tests passing. Blind benchmark: 29 of 29 leaks found,
0 false positive, amounts exact to the cent, scored once without changing any rule.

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

Each finding carries `amount_at_risk` in the contract currency and in EUR, `severity`, the
accountable `owner`, the `evidence` (values compared, plus file, key and CSV line of every source
row) and a `recommended_action`. Full definitions: [contracts/README.md](contracts/README.md).

## Architecture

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

Design rules:

- **Standard library only.** No package to install for the engine; `pytest` for tests.
- **No `float` on money.** Amounts, rates and percentages are `decimal.Decimal`, written to
  JSON as strings. `NaN` and `Infinity` are rejected on read and impossible on write.
- **Fail closed.** One schema anomaly blocks the run; the report lists every anomaly with file,
  row, column, value and what was expected, never an absolute path.
- **Thresholds in data.** Every threshold lives in `revops_policy.csv`, never in code.
- **Deterministic.** Same inputs, same `as_of_date`, same code: byte-identical `run.json`.
  No timestamp, no randomness.

## Run

```bash
python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json \
    --redact-pii --pii-salt-file salt.txt --export-csv output/findings.csv
python -m engine.benchmark --data blind_test_data
python -m pytest -v
```

Exit codes: `0` report written, `1` inputs blocked by validation, `2` usage error or unsafe
path, `3` internal or configuration error. Every failure carries a stable code
([docs/error-codes.md](docs/error-codes.md)) and a response in the [runbook](docs/runbook.md).
Paths must stay inside the working directory: `..`, symbolic links and absolute paths
elsewhere are refused.

`--log-format json` writes one JSON event per line on stderr for a log collector: run context,
counts and hashes, never an account name, an input value, the salt or an absolute path.

**Integrity of the demo.** `make integrity` checks that the demo report matches its checksum and
its seal, and that a fresh run on the committed data reproduces every demo file byte for byte.
`make integrity BASE_URL=https://<demo>` also checks the deployed files and security headers.
It runs daily in GitHub Actions and opens an issue when it fails.

**Web viewer.** The viewer reads same-origin files only, so serve the folder over HTTP. `make serve`
applies the exact security headers of the hosted demo (`ui/vercel.json`):

```bash
make serve                                   # then open http://127.0.0.1:8000/?sample
```

It opens the demo by default (badge *Demo · Synthetic data*), can load any local `run.json` into
memory only, and has a *Clear session* button. Views: Overview, Exceptions register, Billing
support queue, Benchmark, Audit and governance. English and French.

## Results on the demo data (`sample_data/`, as of 2026-11-30)

64 deals, 91 invoices, 56 settlements, 244 daily FX rates. Data checks: 5 of 5 passed.
24 findings: 12 High, 8 Medium, 4 Low.

| Figure | EUR | USD | GBP | Consolidated EUR |
| --- | ---: | ---: | ---: | ---: |
| Contracted ARR | 647,640.00 | 340,719.96 | 253,920.00 | 1,262,717.59 |
| Billed ARR | 594,240.00 | 261,939.96 | 233,760.00 | 1,112,497.82 |
| ARR not billed | 53,400.00 | 78,780.00 | 20,160.00 | 150,219.77 |
| Net collection rate | 90.34 % | 80.31 % | 83.72 % | 87.31 % |
| Revenue leakage to verify (R1, R2, R3, R5, R6) | 57,600.00 | 17,564.44 | 19,305.00 | 96,626.70 |
| Collections at risk (R4) | 12,672.00 | 10,880.00 | 9,216.00 | 33,617.33 |
| Unapplied cash (R7) | 1,476.00 | 85.00 | 0.00 | 1,554.85 |
| Duplicate billing exposure (R8) | 1,536.00 | 0.00 | 0.00 | 1,536.00 |

Consolidation uses the 2026-11-30 closing rates of `fx_rates.csv` (synthetic).

## Benchmark

The engine runs without the answers; `engine/benchmark.py` then compares its findings with
`expected_findings.csv`. Pass criteria: recall ≥ 95 %, precision = 100 %, no decoy fired.

| Set | Built by | Recall | Precision | Severity | Amounts exact | EUR gap | Decoys fired |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample_data` (development) | `tools/generate_sample_data.py` | 24 / 24 | 24 / 24 | 24 / 24 | 24 / 24 | 0.00 | 0 / 13 |
| `blind_test_data` (validation) | `tools/generate_blind_test.py` | 29 / 29 | 29 / 29 | 29 / 29 | 29 / 29 | 0.00 | 0 / 13 |

The blind set comes from a separate generator written from the specification only, with
another as-of date (2026-12-31), other thresholds (cap 12 %, 5 days, 3 attempts, 10 days, FX
tolerance 1.50 %) and cases absent from the sample (USD paid in GBP, favourable FX deviation,
triplicate invoices, partial payment plus reversal, mixed settled and pending cover). It was
scored once, and no rule was changed after.

**Read this score with its limit:** the same project wrote the rules and both generators. A
perfect score shows that the engine implements its specification exactly; it does not prove
coverage of real-world leakage patterns the specification does not describe.

## Security and privacy

| Threat | Control | Test |
| --- | --- | --- |
| Spreadsheet formula injection | Text starting with `= + - @` tab or CR rejected at input; neutralized on CSV export | `test_security_and_ethics.py` |
| Path traversal | CLI paths confined to the working directory; `..` and symlinks refused | idem |
| Resource exhaustion | 50 MB and 250,000 rows per file, checked before parsing | idem |
| Tampering | SHA-256 of every input, contract and engine source; sealed report body; `run.json.sha256` sidecar | idem |
| Personal data in shared reports | `--redact-pii` with a run-time salt (≥ 16 bytes, never written out) | idem |
| XSS in the viewer | Values rendered with `textContent` / DOM APIs only; no HTML sinks | `test_ui.py` |
| Data exfiltration from the viewer | CSP `default-src 'self'; connect-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'` | `test_ui.py`, browser check |
| Persistence of loaded reports | Memory only, no `localStorage`; *Clear session* purges | `test_ui.py` |

Security policy and private reporting: [SECURITY.md](SECURITY.md). Threat model (STRIDE, 21
threats, each control tied to the test that proves it): [docs/threat-model.md](docs/threat-model.md).

## Repository layout

```
contracts/        5 CSV contracts + README (semantics, rules, thresholds)
engine/           schema, fx, policy, rules/ (R1–R8), kpis, report, audit, paths, cli, benchmark,
                  errors (code catalogue), events (structured logs); never uses the network
ops/              integrity check of the demo (repository and deployed site), header rules
docs/             threat model, runbook, error codes
sample_data/      development set + expected_findings.csv + manifest.json
blind_test_data/  blind validation set (independent generator)
tools/            generate_sample_data.py, generate_blind_test.py
tests/            260 tests: schema, rules, invariants, generators, integration, security, headers, UI
ui/               static viewer + demo run and benchmark files
ETHICS.md         use limits, data protection, known limits
```

## License

[PolyForm Noncommercial 1.0.0](LICENSE): free to read, run, study and reuse for any
noncommercial purpose. Commercial use requires the author's written permission.
Required notice: see [NOTICE](NOTICE).

## Authorship

Specifications, architecture, data contracts, control design, security model and governance
were designed by **Marie Védrine (Maé) Mpah Lolo**. The implementation was produced with the
assistance of AI coding agents, under her direction.
