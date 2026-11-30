# Data contracts — RevOps Reconciliation Gate

Four CSV inputs, one contract each (`*.contract.json`). The engine validates every file
against its contract **before** any control runs. If any file fails, no report is produced:
the engine returns the list of schema anomalies (file, row, column, value, expected).

| File | Grain | Primary key | Joins |
| --- | --- | --- | --- |
| `crm_deals.csv` | one deal | `deal_id` | — |
| `billing_invoices.csv` | one invoice | `invoice_id` | `deal_id` → `crm_deals` |
| `bank_settlements.csv` | one cash movement | `settlement_id` | `invoice_id` → `billing_invoices` (nullable) |
| `revops_policy.csv` | one threshold | `policy_key` | — |

## Columns added to the original brief

| File | Column | Why |
| --- | --- | --- |
| `crm_deals.csv` | `currency` | Without a contract currency, a USD invoice on a EUR deal cannot be detected. |
| `billing_invoices.csv` | `currency` | Same reason; also required to sum cash per currency. |
| `billing_invoices.csv` | `billing_period_start` | Distinguishes the 3rd monthly invoice of a deal from a duplicate invoice. |

## Parsing rules (apply to every file)

- Encoding UTF-8, comma separator, header row required, column order free, extra columns rejected.
- Dates: ISO `YYYY-MM-DD` only.
- Amounts: decimal with a dot, at most 2 decimals, parsed with `decimal.Decimal` — never `float`.
- Empty string = null. A required column may never be null.
- Duplicate primary key = schema error.
- A foreign key pointing to a missing row = schema error (except a null `invoice_id` in settlements).

## Business semantics

- **Reference date (`as_of_date`)** is a run parameter, not data. Every "days late" is computed
  against it, so a run is reproducible. The sample uses `2026-11-30` (see `sample_data/manifest.json`).
- **Expected invoice amount (excl. tax)** for a `closed_won` deal:
  `monthly` → `contracted_mrr`; `annual` → `contracted_mrr × 12`.
- **`contracted_mrr` is net of discount.** List MRR is derived as
  `contracted_mrr / (1 − discount_pct / 100)`.
- **Void invoices** are ignored by every control.
- **Cash received for an invoice** = sum of `settled_amount` where `status = settled`.
  `pending` is not cash yet; `reversed` is cash taken back.
- **Amount comparison** uses `amount_tolerance` from the policy (absolute, in invoice currency).
- **KPIs are reported per currency.** No FX conversion in v1: a deterministic engine has no
  trustworthy rate to apply.

## Controls, severity and amount at risk (proposed — to be confirmed before coding the engine)

| Rule | Triggers when | Amount at risk | Severity |
| --- | --- | --- | --- |
| `R1_UNBILLED_WON` | `closed_won`, `as_of − close_date > max_days_close_to_invoice`, no non-void invoice | Value of the first billing period | High |
| `R2_CONTRACT_INVOICE_MISMATCH` | Non-void invoice whose `billed_amount` differs from the expected amount by more than the tolerance, or whose currency differs from the deal | `|billed − expected|`; the full expected amount if currency differs | High if ≥ 1,000 or currency differs; Medium if ≥ 100; Low otherwise |
| `R3_UNAUTHORIZED_DISCOUNT` | `closed_won`, `discount_pct > max_discount_pct_without_approval`, `approval_status ≠ approved` | 12 × list MRR × (discount − cap) / 100 | High if `rejected`; Medium otherwise |
| `R4_FAILED_PAYMENT_DUNNING` | Invoice `failed` or `past_due` | Invoice total incl. tax | High if `attempt_count ≥ dunning_critical_attempts` or days past due ≥ `dunning_critical_days_past_due`; Medium otherwise |
| `R5_INVOICE_CASH_GAP` | Invoice `paid` whose settled cash differs from billed + tax by more than the tolerance | Billed + tax − settled cash | High if neither settled nor pending cash exists (missing or reversed); Low if the gap is fully covered by `pending` cash; Medium otherwise (partial payment) |

Known gap, kept out of v1 on purpose: **unapplied cash** (a settlement with no `invoice_id`).
The sample contains one such row so the gap stays visible.
