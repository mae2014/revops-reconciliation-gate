# The installed application

Status: candidate, tried on invented data only. The application shows, on the client's own screen, the control of three tables
described in [onboarding-ledgers.md](onboarding-ledgers.md). It adds no rule about money: `onboarding` reads, `rrg_workspace`
decides, the application asks, shows and remembers. The screens are in French, like this journey.

## Installing

`INSTALLER-MAC.command` and `INSTALLER-WINDOWS.bat` look for Python 3.11 or later, copy the application into the person's own
folders and create an icon. No administrator right, no download, no dependency.

| | The program | The icon | What it remembers |
| --- | --- | --- | --- |
| macOS | inside the icon | `~/Applications/Reconciliation Gate.app` | `~/Library/Application Support/Reconciliation Gate` |
| Windows | `%LOCALAPPDATA%\Programs\Reconciliation Gate` | Start menu and Desktop | `%APPDATA%\Reconciliation Gate` |

The icon starts a program that only this computer can reach, and opens it in the browser. Opening the icon again shows the same
one. It stops with **Quitter**, or on its own 30 minutes after its last page was closed. Installing again replaces the program and
keeps what it remembers.

## The journey

1. **Choose a folder.** The computer's own window opens. Nothing is copied: files are read where they are.
2. **Confirm the columns, once.** For each table, the application shows its place, the column used for each need and up to three
   values of it. Nothing is controlled before this. When a header is not one of the known ones, Gate **proposes** the column: from
   its title (French or English words), and only if the cells below look like it; or because it is the only column of this shape.
   A proposal is marked as such, and becomes true when the person confirms. A title that could mean an amount with tax is never
   proposed for an amount without. What stays in red has no safe answer.
   When the column does not exist, one answer can be given for every line: the currency, what makes an amount billable, no VAT, the
   days to pay, no mobile payment. This answer is for this table only and is repeated with the result. `FCFA` names two currencies,
   so Gate asks which one, once.
   The choice is kept for this folder. It is asked again when a file, a sheet or a used header changes.
3. **See the result.** It is computed on the day of today, or on the date chosen in the settings.
4. **It follows the files.** The folder is looked at every two seconds. When a file changed and has stayed the same for one more
   look, the control runs again. The page says what is new and what has gone since the last reading.

The example is the fictional company of Douala, on its own date. It is labelled as invented on every screen.

## What the page says

- **Causes, not a long list.** Findings are grouped by cause, in the order of the two reviews, with a count and a total per
  currency. The largest amounts come first. Currencies are never added together, and neither are the two reviews.
- **The alert threshold** is one amount per currency, chosen by the client. A smaller finding leaves the lists, never the totals:
  each cause states how many are under the threshold and how much they make together. A finding without an amount is always shown.
  Without a threshold, everything is shown.
- **One finding** shows what was compared, the amounts, and the file, sheet and line of each source.
- **A partial control** says so first, with what to correct and who is left out.
- Up to 2,000 findings per cause are sent to the page, the largest first. It says so. The list to save holds them all.
- **The list to save** is a CSV for a French spreadsheet. Text that a spreadsheet would run as a formula is neutralised.

## What it remembers

One file, `reglages.json`, readable by this person's account only. It holds folder paths, column choices, the headers and places that
were confirmed, thresholds, dates and delays. **It never holds a customer, an invoice or an amount found.** Results stay in memory and
go when the application stops. So there is no history between two sessions yet.

## Safety

- It listens on `127.0.0.1` only and makes no outside request.
- Each start draws a random key. It reaches the page in the part of the address that browsers never send, and every request for
  data must carry it in a header. Another page or program cannot read or change anything without it.
- A request whose `Host` is not this exact address is refused, which stops a hostile site from posing as it.
- The page has the strict policy of the public viewer. Text from a file is written as text, never as HTML.
- The files of the client are opened for reading only. A folder with more than 200 tables is refused.
- An unexpected error shows its kind only, never a value or a path.

## Limits

- Python 3.11 or later must be there first. The installers say where to find it. The application is not signed by Apple or
  Microsoft, so the computer asks for a confirmation the first time.
- One person, one computer, one folder at a time. No account, no sharing, no mail yet.
- French only. Three-table control only: the five-file journey keeps its own command and viewer.
- No follow-up of a finding until the money arrives yet.

## Dimensions

| Dimension | What is done here |
| --- | --- |
| Front-end | One page in the grammar of `design-system.md`, no framework, no outside request |
| API and back-end logic | A small local interface over the existing readers and reviews |
| Database and storage | One settings file, no result stored |
| Authentication and permissions | A random key per start; the operating system protects the files |
| Hosting, cloud, CDN, load balancing | None: it runs on the client's computer |
| CI/CD | Tests of the page in a browser; the macOS and Windows jobs install it, open its icon and read the example |
| Security | See above, and threats T25 to T28 |
| Rate limiting | Requests are bounded in size; one control at a time |
| Error tracking | Messages with places, never values; unexpected errors by kind |
| Availability and recovery | A damaged settings file is set aside, and the application starts empty |
