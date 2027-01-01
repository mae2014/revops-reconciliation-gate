# Onboarding: three hand-kept tables

Status: candidate, tried on invented data only. `python -m onboarding carnets FOLDER --date YYYY-MM-DD` reads the tables a
small finance team really keeps, then runs the [billing](../specs/workspace/v0.2/billing-review.md) and
[cash](../specs/workspace/v0.2/cash-review.md) reviews. It stands in front of `rrg_workspace`, which keeps its own strict
checks. The engine, its contracts and the other onboarding commands are unchanged.

## The three files

CSV files or sheets of an Excel workbook, found by their columns: their names are free. See
[onboarding-files.md](onboarding-files.md). Column order is free. Other columns are ignored and announced. A comma, a semicolon or
a tab may separate the cells of a CSV file.

| File | Needed | Optional |
| --- | --- | --- |
| `contrats.csv`, one line per amount to invoice | N° contrat, Client, Facturable, Échéance ou livraison, Montant HT, Devise | Preuve, Note |
| `factures.csv`, one line per invoice line or credit note | N° facture, Date, Client, N° contrat, HT, TVA, Devise, Échéance | Observation, Période |
| `paiements.csv`, one line per receipt | Date, Libellé, Client, Crédit, Devise, Mode | Statut, Frais, Retenue à la source, Attestation reçue le |

Four facts are usually missing from such tables and cannot be deduced, so they are asked for: what makes an amount billable
(**Facturable**: `à date`, `à la livraison`, `à l'étape`), the mobile-money **Frais**, the **Retenue** withheld by a
customer, and the date its **Attestation** arrived.

## Reading

1. **Nothing is guessed.** An amount or a date with two readings is refused, as in [onboarding.md](onboarding.md). One case is
   settled by the currency: XAF and XOF have no cents, so `400.000` is 400000. `FCFA` alone is refused: it names two
   currencies.
2. **Customers** are the same when their names differ only by case, accents, spaces or hyphens. Any other difference makes two
   customers. A payment then looks like a payment by another company, which suspends the reminder.
3. **The same line pasted twice** in contracts or invoices counts once and is announced. Two identical receipts are both kept,
   because a customer can pay the same amount twice, and are announced. One invoice number with two dates, customers,
   currencies or due dates is refused. With only another contract or amount, it is a second line of that invoice.
4. **Note** in contracts: `nouveau prix 5600000 (OK direction)` is an approved amendment; `(à valider)` or `(en attente)` a
   pending one. The approval date is not in the table: the amendment is taken as known at the trigger date.
5. **Observation** in invoices: `annulée`; `avoir sur FAC-028` with negative amounts; `remplace FAC-044`, for information.
6. Any other note is listed by line as unread. A note that speaks of a price, a cancellation or a credit without following these
   forms is refused, because it could change an amount.

## Linking

- **Invoice to contract amount.** One amount in the contract: that one. Several: the one given in `Période`, else the latest
  one on or before the invoice date. When this would put two invoices on one amount and leave an earlier one without any,
  the command stops and asks for `Période`.
- **Receipt to invoice.** Only the invoice numbers written in the label count, never an equal amount. A number is looked for
  only when it has a letter or at least four digits.
  - One invoice named: the receipt pays it, up to what is still open. The rest stays unmatched.
  - Several named, and the receipt covers everything still open on them: Gate **proposes** to settle them all and leaves the
    rest unmatched. Each proposal is printed "à confirmer". Decision of the author, 29 December 2026.
  - Several named, and the receipt does not cover them: nothing is split. The customer must say how.
- A mobile-money receipt needs its fee, `0` when there is none. Without it, the fee would look like a debt of the customer.
- A withholding names one invoice only.

## Lines set aside

One wrong line must not hide everything else, and must not make Gate say something false either. Decision of the author,
30 December 2026.

1. **A wrong line is set aside**, with its place and what to write. It is never corrected or completed by Gate.
2. **A wrong line in contracts or invoices takes its customers out of the whole control.** A missing invoice would look like
   "never invoiced", so nothing at all is said about them. The customers of a line are the one it names, those of its contract
   number, those of its invoice number and, for a credit note, those of the invoice it cites. Customers that share a contract or
   invoice number go out together.
3. **A wrong line in receipts suspends reminders**, and nothing else: for the customer it names and for those of the invoices its
   label cites. The billing control does not use receipts and stays complete.
4. **A receipt that links a customer in the control to one taken out** is not used, and suspends the reminder of the first.
5. **A wrong receipt that names no known customer and cites no invoice** could come from anyone: every reminder is suspended.
6. **A wrong contract or invoice line that leads to no customer** blocks the control, because no "never invoiced" could be
   trusted. So does a file that cannot be read as a table, or a control with no customer left.
7. The other lines of a customer taken out are not checked. Correcting one line can therefore reveal another.
8. The output starts with `CONTRÔLE PARTIEL`, then: what to correct, the lines used out of the lines read, the customers taken
   out, the contract amounts that could be read on them, and the suspended reminders. The exit code stays 0.

What this guarantees: compared with the corrected tables, a partial control never adds a reminder or an amount to invoice. It
can only say less. A test corrupts each cell of each line of the fictional company and checks it. The guarantee assumes that
what is still readable on the wrong line, its customer and its numbers, is right.

## Output

The assumptions and the proposed splits come first, then the two reviews, on screen. No file is written and none is changed.
Errors give the file, line and column, never the value. Exit codes are those of the other commands.

## Limits

- Files and Excel: see the limits in [onboarding-files.md](onboarding-files.md).
- A credit note on an invoice with several lines, a refund and a split withholding are refused.
- The days allowed to invoice are one figure for all contracts, `--delai`, 5 by default. It is announced.
- Receipts are named by their line number. A new export can renumber them.

## Dimensions

API and back-end logic: conversion and linking. Security: strict reading, bounded files, no value in errors. CI/CD: tests,
strict types, coverage. Error tracking: file, line and column.
Availability: a partial control that states its own coverage. The others are unchanged at this stage.
