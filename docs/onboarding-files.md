# Onboarding: which files are read, and how Excel is read

Status: candidate, tried on invented data only. This page covers the files themselves. What the columns mean is in
[onboarding.md](onboarding.md) and [onboarding-ledgers.md](onboarding-ledgers.md). No file is ever changed.

## Which table is which (`carnets`)

1. The folder is searched, not its subfolders. CSV, `.xlsx` and `.xlsm` files are opened, and every visible sheet is a table.
   Hidden files and the `~$` files of an open workbook are skipped.
2. **A table is recognised by its columns, never by its name.** It is the contracts, the invoices or the receipts when it has every
   needed column. Case, accents, spaces and punctuation in headers do not count, and `N°`, `No` and `Numéro` are the same.
3. The header is looked for in the first 20 lines that are not empty, so a title may stand above it.
4. **Two tables that fit the same role are refused**, with both places: adding them could count a line twice, choosing one could
   hide payments. So is one table that fits two roles.
5. A file named `contrats`, `factures` or `paiements` that lacks a needed column is refused, even when another table fits. Otherwise an
   old copy could replace the real one without a word.
6. Every table used is announced with its place, and so is every file or sheet left aside, with the reason.

For `verifier` and `rapport`, files keep their fixed names, as `.csv` or `.xlsx`. In a workbook, the sheet is the one that has the
needed columns.

These are the only headers that the commands know. The installed application also proposes columns under other titles, and a person
confirms them: see [local-app.md](local-app.md).

## What a cell of a workbook says

| Cell | Read as |
| --- | --- |
| Number | Its value to 15 significant digits, as Excel shows it. A number is never read as thousands: 1.234 stays 1.234 |
| Percentage | The number shown: 15 % is 15 |
| Date | The day, in both calendars of Excel (1900 and 1904). The display order of day and month does not matter |
| Number with leading zeros or a prefix in its format | The number shown: `00042`, `FAC-042` |
| Formula | The result last saved by Excel |
| Text | The same rules as a CSV cell |

## What a workbook refuses

These cells have a value that would be wrong or uncertain. In a column that Gate uses, the line is wrong, with its place.

- An Excel error such as `#REF!` or `#N/A`.
- A formula without a saved result.
- A cell under a merged range, except the first: Excel keeps the others empty.
- **Struck-through text.** A person reads it as cancelled, and a program does not see it.
- A number of more than 15 digits: Excel has already lost the last ones.
- Any other number that its format turns into a reference, for instance `2026-001` stored as 2026001.
- An amount with more decimals than its currency: the cell shows a rounded amount and holds another one.

**Dates already swapped by Excel.** When day and month are in the other order than the computer expects, Excel converts
`05/03/2026` into another day and leaves `25/03/2026` as text. The trace is a column where every text date has a part above 12 and
every real date a day of 12 or less. Such a file is refused as a whole: nothing says which dates are right.

A line made of the word Total and numbers only is ignored and announced (`carnets`).

## Limits

- `.xls`, `.ods`, `.numbers` and protected workbooks are not read. The message says how to save them as `.xlsx`.
- Several sheets of one role, for instance one per month, are refused. They are not added up yet.
- Hidden lines, as left by a filter, are read and announced. Hidden sheets are not read, and are announced.
- Colours and comments are not read. A strike-through on part of a cell only is not seen.
- A formula gives its last saved result. Gate cannot know that it is out of date.

## Safety

The reader uses the standard library only. Macros, links and formulas are never run. A document type declaration in the XML is refused,
which closes entity attacks. A workbook is limited in size before and after decompression, and read as a stream. Errors give the
place, never the value.

## Dimensions

API and back-end logic: recognition and cell reading. Security: bounded decompression, no XML entity, nothing executed, no value in
errors. CI/CD: tests, strict types, coverage. Error tracking: file, sheet, line and column. The others are unchanged at this stage.
