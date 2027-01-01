# Onboarding: from a client's exports to a first report

Status: candidate. It is a step **in front of** the engine. The engine, its contracts and its validation are
unchanged: whatever this step writes must still pass them. The commands and messages are in French.

## Why

The contracts ask for `D-1234` and `INV-12345` keys, ISO dates, dot decimals and comma-separated files. A real
CRM, billing or bank export has none of these. This step converts what is certain, explains what is wrong in
plain words, and gives the results back with the client's own references.

## Commands

| Command | Effect |
| --- | --- |
| `python -m onboarding guide` | Asks a few questions and does the rest: example, templates, checks, summary. |
| `python -m onboarding modeles mes-donnees` | Creates the folder with five files to fill in. Refuses a folder that exists. |
| `python -m onboarding verifier mes-donnees --date 2026-11-30` | Checks the files. Writes `A-CORRIGER.csv` when something is wrong. |
| `python -m onboarding rapport mes-donnees --date 2026-11-30` | Checks, then runs the engine and writes the summary. |

`OUVRIR-MAC.command` and `OUVRIR-WINDOWS.bat` start `guide` on a double click. They only look for Python 3.11 or
later and say where to get it; they download and install nothing. The scripts are not signed, so macOS and Windows
can warn the first time. CI runs both.

Exit codes are the engine's: 0 done, 1 files to correct, 2 usage or unsafe path, 3 unexpected error.

## Guarantees

1. **Nothing leaves the computer.** Standard library only, no network, paths inside the working directory.
2. **The source files are never changed.**
3. **Nothing is guessed.** A value with two possible readings is refused, with both readings explained:
   - `1,234` or `1.234` as an amount;
   - `03/04/2026` when no date in the file shows which of day and month comes first, unless `--dates jma`
     or `--dates mja` says so.
4. **Every conversion is announced:** separator, encoding, date order, dropped time of day, ignored columns.
5. **Every assumption is announced.** It applies only when a whole optional column or file is missing, or when
   the column is empty on every line. An empty cell in a column used elsewhere in the file is an error when the
   contract requires it, except for the salesperson, which is only a label.

   | Missing | Value used | Said to the client |
   | --- | --- | --- |
   | discount and approval columns, both | 0, `not_required` | discounts (R3) are not checked |
   | salesperson | `Non renseigné` | - |
   | collection attempts | 0 | R4 severity depends on the delay only |
   | failure reason | empty | - |
   | payment method | `bank_transfer` | shown in the evidence, not verified |
   | instructed currency and amount, both | empty | conversions (R6) are not checked |
   | exchange rate file | no rate | fine when everything is in EUR; otherwise the engine blocks |
   | thresholds file | the project's default thresholds | the defaults are named |

   `plan_tier` and `payment_terms_days` are required by the contract but read by no rule: a constant is written.
6. **References.** When every key of a kind already matches the contract, keys are kept. Otherwise all of them are
   replaced, in sorted order, and `correspondance.csv` gives both. The summary and the register use the
   client's references, files and lines. A duplicate or unknown reference is an error, never merged.
7. **A missing exchange rate is never filled in** from a neighbouring day.
8. **No false comfort.** A deals or invoices file without any row is refused. A payments file without any row is
   accepted and announced.
9. **No stale result.** Earlier results in the output folder are removed before each check.
10. **The terminal never shows a cell's value.** Values appear only in the files written locally.

## Outputs, in `output/mon-rapport/` by default

- `RESUME.html`: the five first actions in the engine's order (severity, then EUR amount), the totals per
  exposure, what was assumed and converted. Exposures are never added together. Amounts are to be verified.
- `constats.csv`: every finding, in French, for a French spreadsheet (semicolon, decimal comma).
- `rapport.json`: the engine's sealed report. It uses the contract's keys.
- `correspondance.csv`, only when keys were replaced.
- `prepare/`: the five files the engine read.

These files hold customer data. `mes-donnees/` and `output/` are ignored by Git.

## Large volumes

Goal, set by the author on 30 December 2026: one million invoices a year. The contracts stop one run at 9,999 deals and
99,999 invoices or payments. Above that, this step cuts the files into parts, runs the engine on each and joins the results.

1. **Whole deals.** A deal stays in one part with all its invoices and all their payments. Every rule of the engine looks at
   one deal, one invoice or one payment, so no rule loses anything it needs. A payment without an invoice goes to any part.
2. **Duplicates and unknown references** are checked on the whole files, before the cut.
3. **Same result.** The register and the summary are the ones a single run would give, in the same order. A test compares
   them cell by cell on files that fit in one run.
4. **All or nothing.** If one part has an error, no result is written.
5. **Said to the client**: the number of parts, on screen and in the summary.
6. `rapport.json` is then a joined report, sealed by this step. Its keys start with the part (`P02/D-0001`) and
   `correspondance.csv` gives the client's own. Totals are the engine's formulas applied to the sums of the parts.
   `audit_trail.parts` lists the seal of each engine report. An input fingerprint is the SHA-256 of the parts' own
   fingerprints, one per line. The viewer's source check, which needs one file per fingerprint, does not apply to it.
7. One deal above 99,999 invoices or payments is refused.

Files: 1,500,000 rows and 300 MB at most for one client file. The engine's own limits do not change.

Measured on 1 January 2027, on one fictional company with 5,029 planted mistakes: 1,046,631 invoices, 946,241 payments and
108,900 deals, in 11 parts, took 161 seconds and 2 GB of memory on a two-processor Linux machine. Every mistake was found,
amounts exact, nothing else reported. This shows the volume holds; the data was clean and written by the same author.

## Limits

- CSV and `.xlsx`, under fixed names. Excel cells and their limits: [onboarding-files.md](onboarding-files.md).
- EUR, USD and GBP only, as in the contracts.
- One contract amount per deal; no credit notes and no negative amounts.
