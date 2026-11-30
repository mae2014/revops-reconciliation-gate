# RevOps Reconciliation Gate

Deterministic controls between what was **sold** (CRM), what was **billed** (billing system)
and what was **collected** (bank). Every number comes from a rule applied to input rows; no
model generates or estimates a figure.

> Status: step 1 of 4 — structure, data contracts and synthetic sample. Engine, tests and UI
> are not implemented yet.

## Repository layout

```
revops-reconciliation-gate/
├── contracts/                       # strict input contracts (step 2) — done
│   ├── README.md                    # parsing rules, business semantics, rule definitions
│   ├── crm_deals.contract.json
│   ├── billing_invoices.contract.json
│   ├── bank_settlements.contract.json
│   └── revops_policy.contract.json
├── sample_data/                     # synthetic B2B SaaS company — done
│   ├── crm_deals.csv                # 59 deals
│   ├── billing_invoices.csv         # 84 invoices
│   ├── bank_settlements.csv         # 51 settlements
│   ├── revops_policy.csv            # 5 thresholds
│   ├── expected_findings.csv        # ground truth: 18 findings the engine must return
│   └── manifest.json                # as-of date, counts, decoys, known gaps
├── tools/
│   └── generate_sample_data.py      # deterministic generator (byte-identical on re-run)
├── engine/                          # step 3 — planned modules:
│   ├── schema.py                    #   load CSVs, validate against contracts, block on error
│   ├── policy.py                    #   typed thresholds from revops_policy.csv
│   ├── rules/                       #   r1_unbilled_won … r5_invoice_cash_gap
│   ├── kpis.py                      #   contracted / billed ARR, collected cash, leakage, NCR
│   ├── report.py                    #   run.json output contract consumed by the UI
│   └── cli.py                       #   python -m engine.cli --data sample_data --as-of 2026-11-30
├── tests/                           # step 3 — unit + integration, incl. ground-truth test
│   └── fixtures/                    #   malformed files: missing column, bad enum, dup key…
└── ui/                              # step 4 — static, bilingual EN/FR, ?sample mode
```

## Sample dataset

Synthetic B2B SaaS company selling in EUR, USD and GBP, as of **2026-11-30**. All names and
figures are fictitious.

| Rule | Planted findings | Decoys (must NOT fire) |
| --- | --- | --- |
| R1 Unbilled won deals | 3 | 4 (within 3 days, exact 3-day boundary, lost, in negotiation) |
| R2 Contract-to-invoice mismatch | 4 (old price, annual billed as monthly, overbilling, wrong currency) | 2 (cents rounding, voided and reissued invoice) |
| R3 Unauthorized discount | 3 | 3 (approved exception, exactly at cap, lost deal) |
| R4 Failed payment & dunning | 4 | 1 (open, not yet due) |
| R5 Invoice-to-cash gap | 4 (no cash, partial, chargeback, pending) | 1 (two transfers adding up exactly) |

Regenerate: `python tools/generate_sample_data.py`

## Design principles

- Money is `decimal.Decimal`, never `float`.
- A schema failure blocks the report and lists every anomaly; there is no partial run.
- Thresholds live in `revops_policy.csv`, never in code.
- Every finding points back to the source rows that produced it.
- KPIs are reported per currency; no FX conversion in v1.
