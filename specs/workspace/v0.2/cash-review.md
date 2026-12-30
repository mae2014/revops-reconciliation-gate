# REV-002 · Cash review · candidate 0.2

Status: local candidate, tried on invented data only. This contract covers `rrg_workspace.cash` and the cash part of
`python -m rrg_workspace`. It follows [the billing review](billing-review.md) and reads the same records at the same cutoff.
The engine, `contracts/`, the blind set and the viewer are unchanged.

## Purpose

Say which invoices are still open, which customers may be reminded, which must be left alone for now, and which money
received is not matched yet. A wrong reminder harms a customer relation, so doubt always suspends it. The review never sends
a reminder, moves money or matches a payment by itself: an equal amount is a clue, not a proof.

## Inputs

| Record | Fields used |
| --- | --- |
| Invoice | identifier, customer, issue date, due date, currency, `issued` or `void`, with its lines and credit notes |
| Payment | identifier, customer who paid, date, gross amount, fee, `settled`, `pending` or `reversed`, withholding claimed |
| Allocation | payment, invoice, amount: what the remittance advice says |
| Withholding certificate | invoice, amount, date received |
| Billing decisions | the obligations found `overbilled` or `to_review` |

Payments and certificates dated after the cutoff are left out. Statuses are read as exported. The gross amount is what the
customer paid; a mobile-money fee is the company's cost and never makes a customer short.

## Which allocations count

An allocation is confirmed when its payment is `settled`, was made by the invoice's own customer, in the invoice's
currency, and the invoice is valid at the cutoff. Nothing is truncated:

- when the allocations of one payment exceed its gross amount, none of them counts;
- when the confirmed allocations on one invoice exceed what was invoiced, before credits, none of them counts.

**A payment by another company** (a parent paying for its subsidiary) does not settle the invoice. The reminder is
suspended and the payment waits for a written confirmation. Decision of the author, 29 December 2026, case D22.

## Decision, one invoice at a time

Total = lines with tax − credit notes with tax. Remaining = total − confirmed cash − certificates received. Cash and
certificates are reported apart: a certificate settles the invoice, but it is not money in the bank.

1. `settled`: the remaining amount is within the tolerance.
2. `credit_balance`: it is negative, for instance after a late credit note. Check it, then return or use it with the customer's
   agreement.
3. `not_due`: the due date is the cutoff or later.
4. `hold`: overdue, but no reminder. First reason that applies:
   - `billing_disputed`: the invoice bills an obligation found `overbilled` or `to_review`;
   - `paid_by_other_company`;
   - `payment_pending`: a payment for this invoice, or a payment of this customer that names no invoice, is on its way;
   - `payment_to_correct`: a payment for this invoice is in another currency, or exceeds a limit above;
   - `certificate_missing`: the customer withheld a tax and the certificates do not cover it yet. Ask for the certificate;
   - `unmatched_cash`: this customer has money received that is not matched;
   - `line_set_aside`: the caller names this customer as suspended, because a receipt that may be theirs could not be read
     (see [onboarding](../../../docs/onboarding-ledgers.md)). The strict reader of `rrg_workspace.records` never does.
5. `remind`: overdue, and nothing above. Reason `payment_returned` when a payment for it was reversed, `partly_paid` when
   some cash or certificate counts, `unpaid` otherwise. A person still decides.

## Decision, one settled payment at a time

`matched` when its confirmed allocations equal the gross amount. Otherwise `unmatched`, with the amount left and the first
reason that applies: `above_payment`, `other_company`, `other_currency`, `invoice_not_valid` (void, or issued after the
cutoff), `above_invoice`, `no_invoice` (no allocation at all), `remainder`. Pending and reversed payments give no amount.

Amounts are never added across currencies. Unmatched cash, open invoices and billing gaps are never added together.

## Reading and command

`rrg_workspace.records` also reads `payments`, `allocations` and `withholdings`, under the same strict rules. An issued invoice
without any line is refused, because its amount would be unknown. The command prints both reviews. Exit codes are unchanged.

## Limits

- The date of a reversal is not in the files: a returned cheque counts as returned at any cutoff.
- Unmatched cash of a parent company does not suspend its subsidiaries, unless an allocation names their invoice.
- A certificate is trusted as declared. Withholding rules and their effect on tax need an accountant in each country.
- No partial confirmation by a parent, no exchange between currencies, no refund, no accounting entry.
- The trials are written by the author of the code. A new blind set is required before claiming a detection rate.

## Dimensions

API and back-end logic: pure functions. Security: strict reading, no value in errors. CI/CD: tests, strict types and
coverage. Error tracking: file, line and column. The others are unchanged at this stage.
