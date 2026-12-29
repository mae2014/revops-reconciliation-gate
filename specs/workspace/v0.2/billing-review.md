# REV-002 · Billing review · candidate 0.2

Status: local candidate, tried on invented data only. This contract covers `rrg_workspace.billing`,
`rrg_workspace.records` and `python -m rrg_workspace`. The engine, `contracts/`, the blind set and the viewer are
unchanged. The workspace and the engine never import each other.

## Purpose

Say, for each amount a contract allows the company to invoice, whether it was invoiced, once and at the agreed price.
The exact signed amount is the reference. It is never rebuilt from a monthly figure: 100,000.00 billed 92,000.00 is
short by 8,000.00, not 7,999.96. This review reads invoices, not payments. It never says that money was lost,
recovered or owed by a customer, and never allows a reminder.

## Inputs

| Record | Fields used |
| --- | --- |
| Obligation | identifier, customer, trigger (`schedule`, `delivery`, `milestone`), trigger date, proof, price excluding tax, last day to invoice |
| Amendment | identifier, obligation, old and new price, effective date, `approved` with its date, or `pending` |
| Invoice line | identifier, invoice, customer, obligation, amount excluding tax, tax, issue date, `issued` or `void` |
| Credit note | identifier, invoice line, amount excluding tax, tax, issue date |

Everything is read at one cutoff date. A line or credit issued after it is left out. An amendment effective after it, or
approved after it, was not known: it is left out too. A trigger dated after it creates nothing yet.

Amounts are `Money`. An obligation has a positive price. An invoice line and a credit note have a positive amount and
a tax that is zero or more. A duplicate identifier, an unknown reference or a malformed value refuses the whole review.

## Decision, one obligation at a time

1. **Not triggered** (`not_triggered`): the trigger date is after the cutoff and nothing was invoiced.
2. **To review** (`to_review`, no amount), first reason that applies:
   - `invoiced_before_trigger`: invoiced although the trigger date is after the cutoff;
   - `missing_proof`: a delivery or a milestone without its proof;
   - `currency_conflict`: a valid line, credit or amendment is in another currency than the obligation;
   - `customer_conflict`: a valid line names another customer;
   - `amendment_conflict`: an approved amendment does not start from the price then in force;
   - `credit_above_line`: the credits on a line exceed its amount or its tax.
3. **Price** = the signed amount, then each approved amendment in order of effective date, approval date and identifier.
4. **Net billed** = valid lines minus their credits, excluding tax. A void line and its credits count for nothing.
5. **Gap** = price − net billed. When its absolute value is within the tolerance: `matched`.
6. **Over-billed** (`overbilled`) when the gap is negative. Reason `repeated_amount` when two invoices carry the same
   amount for this obligation, `above_price` otherwise.
7. **Short, but still in time** (`open`): the cutoff is on or before the last day to invoice.
8. **Short and late.** The gap is split in two, and the two parts add up to it:
   - `to_justify`: the part that a document explains without settling it. That document is a pending price cut
     (`reduction_not_approved`), or a credit note without an approved amendment (`credit_without_amendment`). The part is
     the larger of the two, never their sum, since one often restates the other, and never more than the gap;
   - `underbilled`: the rest. Reason `never_invoiced` when no valid line exists, `short_invoice` otherwise.

`to_justify` is a question for the person who agreed to the cut. It is not a loss. This follows the author's decision of
29 December 2026 on case D05.

The tolerance is given per currency by the caller. A currency without a tolerance refuses the review. The trials use zero.
Findings are never netted across obligations, and totals are never added across currencies or kinds.

## Output

One decision per obligation, sorted by identifier, with its price, net billed amount and the identifiers of the
records used. A finding is identified by its obligation and its kind, so the same gap keeps its identity next month.

## Reading the files

`rrg_workspace.records` reads `customers`, `contracts`, `obligations`, `amendments`, `invoices`, `invoice_lines` and
`credit_notes` as in `scenarios/douala/records/`. Fail closed: every anomaly is listed with its file, line and column, never
its value, and no result is given. A row that only points at a refused record adds no second message. Symbolic links, files above 50 MB or 250,000 rows, unknown or missing columns, and
control characters are refused. Identifiers use letters, digits, `-` and `_`. The untidy `exports/` are not read.

The command `python -m rrg_workspace FOLDER --date YYYY-MM-DD` prints these findings, then the
[cash review](cash-review.md), in French. It writes no file and opens
no connection. Exit codes: 0 done, 1 files refused, 2 wrong command.

## Limits

- One line bills one obligation. An invoice covering several periods needs one line per period.
- A pending price increase already invoiced shows as `overbilled`.
- A cancelled contract needs an approved amendment. An amendment to zero is accepted.
- No payment, tax rule, withholding, currency conversion or accounting entry.
- The tolerance, the invoicing delay and the treatment of credit notes need an accountant's review in each country.
- The trials are written by the author of the code. A new blind set is required before claiming a detection rate.

## Dimensions

API and back-end logic: pure functions. Security: strict reading, no value in errors. CI/CD: tests, strict types and
coverage. Error tracking: file, line and column. Database, permissions, hosting, compute, rate limiting, caching,
scaling, recovery and front-end: unchanged at this stage.
