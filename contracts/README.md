# Data contracts — RevOps Reconciliation Gate

Five CSV inputs, one contract each (`*.contract.json`). The engine validates every file
against its contract **before** any rule runs. If anything fails, no rule runs and no KPI is
computed: the engine returns the full list of anomalies (`file`, `row`, `column`, `value`,
`expected`). This is fail-closed.

| File | Grain | Primary key | Joins |
| --- | --- | --- | --- |
| `crm_deals.csv` | one deal | `deal_id` | — |
| `billing_invoices.csv` | one invoice | `invoice_id` | `deal_id` → `crm_deals` |
| `bank_settlements.csv` | one cash movement | `settlement_id` | `invoice_id` → `billing_invoices` (nullable) |
| `revops_policy.csv` | one threshold | `policy_key` | — |
| `fx_rates.csv` | one daily rate | `rate_date, base_currency, quote_currency` | — |

## Columns added to the original brief

| File | Column | Why |
| --- | --- | --- |
| `crm_deals.csv` | `currency` | Without a contract currency, a USD invoice on a EUR deal cannot be detected. |
| `billing_invoices.csv` | `currency` | Same reason; also required to sum cash per currency. |
| `billing_invoices.csv` | `billing_period_start` | Distinguishes the 3rd monthly invoice of a deal from a duplicate (R8). |
| `bank_settlements.csv` | `instructed_currency`, `instructed_amount` | What the payer meant to settle. Separates a partial payment (R5) from a poor conversion (R6). |

## Parsing and input hardening (apply to every file)

- UTF-8 (a BOM is tolerated), comma separator, header row required, column order free,
  **unknown columns rejected**, duplicate column names rejected, ragged rows rejected.
- Dates: ISO `YYYY-MM-DD` only. Amounts: dot decimal, at most the contract scale, parsed with
  `decimal.Decimal` — never `float`. `1e3`, `1,000.50`, `NaN` are rejected.
- Empty string = null. A required column may never be null.
- Duplicate primary key = error. A foreign key pointing to a missing row = error.
- **Formula-safe text:** a column flagged `formula_safe` may not start with `=`, `+`, `-`, `@`,
  tab or carriage return (spreadsheet formula injection). Exports also neutralize these.
- **Resource limits:** a file larger than 50 MB or with more than 250,000 data rows is rejected
  before parsing. A symbolic link in place of an input file is rejected.
- Error messages name files by their base name only; no absolute path is ever reported.

## Business semantics

- **Reference date (`as_of_date`)** is a run parameter, not data. Every "days late" is computed
  against it, so a run is reproducible. The sample uses `2026-11-30`.
- **Point in time.** The input is an export taken on `as_of_date`. A run uses the rows as they stood on
  that date:
  - invoices with `issue_date` after it, and settlements with `settlement_date` after it, are
    left out of every rule and KPI;
  - a `closed_won` deal whose `close_date` is after it is not yet won.
  The report counts what was left out (`data_checks.point_in_time`), so nothing disappears
  silently. Statuses (`paid`, `void`, `failed`…) are read as exported. A later export run on an earlier
  date therefore mixes old dates with new statuses, which is a known limit (below).
- **Won deal** = `stage = closed_won` and `close_date ≤ as_of_date`. Only a won deal creates a
  billing obligation.
- **Billing periods.** A won deal is billed from its `close_date`, every month (`monthly`) or
  every 12 months (`annual`), on the same day of the month. A start date that does not exist in a
  month (the 31st, or the 29th to 31st in February) falls on that month's last day. The CRM export
  has no end date, so a contract is treated as running until `as_of_date`.
  - A period is **due** when `as_of_date − period start > max_days_close_to_invoice`.
  - A period is **billed** when a non-void invoice of the deal has a `billing_period_start` in
    the same calendar month (year and month) as the period start.
- **Expected invoice amount (excl. tax)** for one period: `monthly` → `contracted_mrr`;
  `annual` → `contracted_mrr × 12`.
- **`contracted_mrr` is net of discount.** List MRR = `contracted_mrr / (1 − discount_pct / 100)`.
- **Void invoices** are ignored by every rule, except that cash received on a void invoice is
  unapplied cash (R7).
- **Effective instructed amount** of a settlement = `instructed_amount` in `instructed_currency`,
  or `settled_amount` in `currency` when those columns are empty.
- **Cash received for an invoice** = sum of effective instructed amounts of `settled` movements
  whose effective instructed currency is the invoice currency. `pending` is not cash yet;
  `reversed` is cash taken back.
- **Other-currency cash** for an invoice = `settled` movements tied to it whose effective
  instructed currency differs from the invoice currency, each converted into the invoice
  currency at the reference cross rate on its `settlement_date`.
- **Collectible total** of an invoice = billed + tax. When R2 reports the invoice `overbilled`, the
  collectible total is the expected amount plus tax in the same proportion: the overbilled part is a
  customer liability, not money to collect.
- **Outstanding amount** of an invoice = collectible total − cash received.
- **FX.** `fx_rate` = units of quote currency for 1 EUR. A cross rate X-per-Y on a date =
  `rate(X) / rate(Y)`, with `rate(EUR) = 1`. A rate is required for every currency the data uses
  on `as_of_date` (FX-R1), and on the `settlement_date` of every movement that must be converted:
  a cross-currency settlement (R6) or other-currency cash on an invoice (R5) (FX-R2). A missing
  rate blocks the run. A currency the data never uses needs no rate.
- **Reporting currency** is EUR. Every amount at risk is also expressed in EUR at the
  `as_of_date` closing rate (`amount_at_risk_reporting_eur`). KPIs are given per currency and
  consolidated in EUR at the same rate. Consolidated at-risk totals are the sum of the findings'
  own EUR amounts, so the register adds up to them to the cent.
- **Amount comparison** uses `amount_tolerance` (absolute, in the invoice currency).

## Exposure: which way the money goes

Every finding carries an `exposure`, and the KPIs total each exposure separately, so money owed
to the company is never added to money it owes.

| Exposure | Meaning | Findings |
| --- | --- | --- |
| `revenue_leakage` | Money the company should have billed or collected and has not | R1; R9; R3; R2 `underbilled`; R5 `no_cash` and `partial`; R6 `below_reference` |
| `customer_liability` | Money the company may owe back: billed too much, or received too much, or received without an obligation | R2 `overbilled`, and `no_billing_obligation` once cash came in; R5 `overpaid`; R6 `above_reference` |
| `to_verify` | A reconciliation is incomplete, but the direction is not known yet | R2 `currency`, and `no_billing_obligation` before any cash (the invoice must be cancelled); R5 `pending_only` and `paid_in_other_currency` |
| `collections` | Billed, due and not paid | R4 |
| `unapplied_cash` | Cash received that is not applied to a valid invoice | R7 |
| `duplicate_billing` | The same period billed twice | R8 |

## Rules

`owner` is the accountable function. The deal's account executive is reported separately as
`account_executive`.

| Rule | Owner | Triggers when | Amount at risk | Severity |
| --- | --- | --- | --- | --- |
| `R1_UNBILLED_WON` | Billing Lead | Won deal with no non-void invoice at all, and at least one due period | Due periods × expected amount | High |
| `R2_CONTRACT_INVOICE_MISMATCH` | Billing Lead | Non-void invoice that is not an R8 copy, and either (a) its deal is not won (`no_billing_obligation`), or (b) its currency differs from the deal (`currency`), or (c) its `billed_amount` differs from the expected amount by more than the tolerance (`underbilled`, `overbilled`) | (a) billed + tax, in the invoice currency; (b) the full expected amount; (c) \|billed − expected\| | (a) By EUR amount (High ≥ 1,000; Medium ≥ 100; Low otherwise); (b) High; (c) High if ≥ 1,000, Medium if ≥ 100, Low otherwise (contract currency) |
| `R3_UNAUTHORIZED_DISCOUNT` | VP Sales | Won deal, `discount_pct > max_discount_pct_without_approval`, `approval_status ≠ approved` | 12 × list MRR × (discount − cap) / 100 | High if `rejected`; Medium otherwise |
| `R4_FAILED_PAYMENT_DUNNING` | Billing Support | Invoice of a won deal, not an R8 copy, with an outstanding amount above the tolerance, and either `status` is `failed` or `past_due`, or `status` is `open` with `due_date < as_of_date` | The outstanding amount | High if `attempt_count ≥ dunning_critical_attempts` or days past due ≥ `dunning_critical_days_past_due`; Medium otherwise |
| `R5_INVOICE_CASH_GAP` | AR / Billing Ops | Invoice `paid` of a won deal, not an R8 copy, whose cash received differs from billed + tax by more than the tolerance | See below | See below |
| `R6_FX_RATE_DISCREPANCY` | Treasury | `settled` movement with `instructed_currency ≠ currency`; implicit rate `settled_amount / instructed_amount` deviates from the reference cross rate on `settlement_date` by more than `fx_tolerance_pct` (either direction) | \|instructed_amount − settled_amount / reference\|, in the instructed currency | By EUR amount: High ≥ 1,000; Medium ≥ 100; Low otherwise |
| `R7_UNAPPLIED_CASH` | AR / Billing Ops | `settled` movement with no `invoice_id` (`no_invoice`), or tied to a void invoice (`void_invoice`), or to an invoice not yet issued on `as_of_date` (`invoice_not_issued`) | `settled_amount` | By EUR amount, same bands |
| `R8_DUPLICATE_INVOICE` | Billing Lead | Another non-void invoice exists with the same `deal_id`, `billing_period_start` and `billed_amount`; every copy after the first issued (by `issue_date`, then `invoice_id`) is flagged | Total incl. tax of the copy | By EUR amount, same bands |
| `R9_BILLING_GAP` | Billing Lead | Won deal with at least one non-void invoice, and at least one due period that is not billed | Unbilled due periods × expected amount | High |

**R5 in detail.**

- Gap = billed + tax − cash received in the invoice currency.
- Converted = other-currency cash, converted at the reference rate.
- Remaining = gap − converted.
- Short = collectible total − cash received − converted.
- Over = billed + tax − cash received − converted.
- Band = `max(amount_tolerance, (billed + tax) × fx_tolerance_pct / 100)`.

The first situation that applies wins:

| Situation | When | Amount at risk | Severity |
| --- | --- | --- | --- |
| `paid_in_other_currency` | Other-currency cash exists and \|remaining\| ≤ band | \|gap\|: the invoice is not reconciled in its own currency | Low |
| `overpaid` | Over < −tolerance | \|over\| | Medium |
| (none) | Short ≤ tolerance: the contract amount is paid, and any overbilled excess is R2's | — | — |
| `no_cash` | No settled, pending or other-currency cash | Short | High |
| `pending_only` | Pending cash ≥ short − tolerance | Short | Low |
| `partial` | Otherwise | Short | Medium |

**Separation of rules.**
- R5 compares cash in the invoice currency using the instructed amount, so a conversion loss is
  reported by R6 only, never twice.
- An R8 copy is not also reported by R2.
- R1 and R9 never report the same deal: R1 covers deals never billed, R9 deals whose billing
  stopped or skipped periods.
- R4 covers unpaid invoices and R5 paid ones, so one invoice is never in both.
- **An R4 or R5 finding is not permission to contact or debit the customer.** In two cases, the next step of
  R4, and of R5 `no_cash` and `partial`, asks for a reconciliation instead of a reminder or a retry:
  - (a) the invoice currency differs from the contract, so R2 disputes the invoice;
  - (b) a movement linked to the invoice, dated on or before `as_of_date` and above zero, is `pending`, or is
    `settled` with an effective instructed currency other than the invoice's.
  Case (a) wins. A `reversed` movement alone changes nothing. The situation, amount, severity, exposure and
  escalation are the same in every case.
- R4 and R5 skip R8 copies and invoices without a won deal: those are R8's and R2's, and nobody owes them.
- On an `overbilled` invoice, R4 and R5 work on the collectible total, so the overbilled part is
  counted once, by R2, as a customer liability.

**Clarifications.** These points were raised by the independent author of the blind set; they state what
the rules above already imply.
- A `reversed` movement is not cash received. It is neither added nor subtracted: a reversal is recorded
  by marking the movement itself `reversed`.
- R2 `currency`: the amount and the finding's currency are those of the contract.
- R2 checks (a), (b) and (c) in that order and reports at most one finding per invoice.
- R6 deviation is relative to the reference rate: `(implicit − reference) / reference × 100`.
- `amount_at_risk_reporting_eur` is computed from `amount_at_risk` already rounded to the cent.
- Days past due are never negative. An invoice not yet due counts 0 days, so its R4 severity depends on
  attempts only.
- A settlement finding (R6, R7) carries the `deal_id` of its invoice's deal, or none when there is no invoice.
- FX-R2 needs rates only for movements settled on or before `as_of_date`.

**Ordering.** Findings are sorted by severity (High, Medium, Low), then
`amount_at_risk_reporting_eur` descending, then `rule_id`, then `entity_id`.

## Known limits

- **Statuses are read as exported.** Run on an export taken on `as_of_date`. A later export run on an
  earlier date leaves out later dated rows, but keeps later statuses. For example, an invoice paid in
  December shows as `paid` with no cash on 30 November, and R5 reports `no_cash`.
- **Periods are matched by calendar month.** A contract closed on the 31st and billed on the 1st of each
  following month is out of step by one period, and R9 reports the first one.
- **One invoice bills one period.** A prepaid invoice covering several periods shows as `overbilled`
  (R2) and leaves the later periods unbilled (R9).
- **R4 counts cash in the invoice currency only.** Part of an unpaid invoice paid in another currency is
  still reported as outstanding, but its next step suspends the reminder until the payment is reconciled.
- **No contract end date.** The CRM export has none, so a churned contract still in `closed_won` keeps
  generating R9 findings until the CRM is updated.

## Thresholds (`revops_policy.csv`)

| Key | Unit | Sample value | Used by |
| --- | --- | --- | --- |
| `max_discount_pct_without_approval` | percent | 15 | R3 |
| `max_days_close_to_invoice` | days | 3 | R1, R9 (days allowed to invoice a period after it starts) |
| `dunning_critical_attempts` | attempts | 2 | R4 |
| `dunning_critical_days_past_due` | days | 7 | R4 |
| `amount_tolerance` | currency_amount | 0.01 | R2, R5 |
| `fx_tolerance_pct` | percent | 1.00 | R6 |

`max_payment_terms_days` was requested but is not included: no rule uses it, and a threshold
with no control behind it would suggest a check that does not exist.
