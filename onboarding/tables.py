"""Find the three tables in a folder by their columns. The rules are in docs/onboarding-files.md."""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

from engine.schema import MAX_DATA_ROWS, MAX_FILE_BYTES
from rrg_workspace.money import SUPPORTED_CURRENCIES

from .catalogue import plain
from .convert import UnreadableError
from .reading import HEADER_WITHIN, TO_XLSX, Problem, decode
from .workbook import MERGED, SUFFIXES, Sheet, SheetReader, Workbook

CONTRACTS, INVOICES, RECEIPTS = "contrats.csv", "factures.csv", "paiements.csv"
ROLES = {CONTRACTS: "contrats", INVOICES: "factures", RECEIPTS: "paiements"}
# column -> the header to show first, then the other headers accepted
NEEDED: dict[str, dict[str, tuple[str, ...]]] = {
    CONTRACTS: {
        "contract": ("N° contrat", "Contrat", "N° commande"),
        "customer": ("Client",),
        "trigger": ("Facturable", "Facturable à"),
        "due": ("Échéance ou livraison", "Date"),
        "net": ("Montant HT", "HT"),
        "currency": ("Devise",),
    },
    INVOICES: {
        "invoice": ("N° facture", "Facture"),
        "date": ("Date",),
        "customer": ("Client",),
        "contract": ("N° contrat", "Contrat", "N° commande"),
        "net": ("HT", "Montant HT"),
        "tax": ("TVA", "Montant TVA"),
        "currency": ("Devise",),
        "due": ("Échéance",),
    },
    RECEIPTS: {
        "date": ("Date",),
        "label": ("Libellé",),
        "customer": ("Client",),
        "amount": ("Crédit", "Montant reçu"),
        "currency": ("Devise",),
        "mode": ("Mode",),
    },
}
OPTIONAL: dict[str, dict[str, tuple[str, ...]]] = {
    CONTRACTS: {"proof": ("Preuve",), "note": ("Note",)},
    INVOICES: {"note": ("Observation",), "period": ("Période",)},
    RECEIPTS: {
        "status": ("Statut",),
        "fee": ("Frais",),
        "withheld": ("Retenue à la source", "Retenue"),
        "certificate": ("Attestation reçue le", "Attestation"),
    },
}


_NUMBER = re.compile(r"(numerode|numero|no|nde|n)(?=facture|contrat|commande)")
_TOTAL = re.compile(r"(sous)?tota(l|ux)(general|generaux)?(ht|ttc)?")
_FIGURES = re.compile(r"-?[0-9][0-9 .,'\u2019\u00a0\u202f\u2009]*")
_MALFORMED = "le fichier est mal formé, souvent à cause d'un guillemet jamais refermé"


def heading(text: str) -> str:
    """Compare headers without case, accents, spaces or punctuation. `N°`, `No` and `Numéro` are the same."""
    return _NUMBER.sub("n", "".join(ch for ch in plain(text) if ch.isalnum()), count=1)


NAMES = {
    role: {heading(label): col for cols in (NEEDED, OPTIONAL) for col, labels in cols[role].items() for label in labels}
    for role in NEEDED
}
# An invoice table without a due date: so many days after the invoice. Not something a file can hold.
AFTER_ISSUE = "\x02"
# What the client can say once for a whole table, when it has no such column.
SAME_FOR_ALL: dict[str, dict[str, tuple[str, ...]]] = {
    CONTRACTS: {"trigger": ("à date", "à la livraison", "à l'étape"), "currency": SUPPORTED_CURRENCIES},
    INVOICES: {
        "currency": SUPPORTED_CURRENCIES,
        "tax": ("0",),
        "due": tuple(f"{AFTER_ISSUE}{days}" for days in (0, 15, 30, 45, 60, 90)),
    },
    RECEIPTS: {"currency": SUPPORTED_CURRENCIES, "mode": ("VIR",)},
}


@dataclass(frozen=True, slots=True)
class Chosen:
    """What the client confirmed beyond the headers known from the start."""

    columns: Mapping[str, Mapping[str, str]] = field(default_factory=dict)  # role -> heading -> column ("" for none)
    fixed: Mapping[str, Mapping[str, str]] = field(default_factory=dict)  # role -> column -> value of every line
    places: Mapping[str, str] = field(default_factory=dict)  # role -> the only table these values are for

    def names(self, role: str) -> dict[str, str]:
        return {**NAMES[role], **self.columns.get(role, {})}

    def values(self, role: str, place: str) -> Mapping[str, str]:
        return self.fixed.get(role, {}) if self.places.get(role) == place else {}


KNOWN = Chosen()  # the headers known from the start, and nothing else


@dataclass(slots=True)
class Row:
    file: str  # the role: CONTRACTS, INVOICES or RECEIPTS
    line: int
    cells: dict[str, str]
    place: str = ""  # the file, and the sheet, as the client knows them
    broken: dict[str, str] = field(default_factory=dict)  # column -> why its cell cannot be used

    def __getitem__(self, column: str) -> str:
        return self.cells.get(column, "").strip()


@dataclass(slots=True)
class Table:
    """A CSV file or one sheet, and what its columns say of it."""

    path: Path
    sheet: Sheet | None = None
    header: int = 0  # its line
    roles: list[str] = field(default_factory=list)  # every needed column is there
    lacks: dict[str, list[str]] = field(default_factory=dict)  # role -> needed columns that are not
    why: str = ""  # it cannot be read at all
    first: list[tuple[int, list[str]]] = field(default_factory=list)  # first lines that are not empty, with numbers
    nearest: dict[str, int] = field(default_factory=dict)  # role -> position in `first` of its most likely header

    @property
    def place(self) -> str:
        shown = self.path.name + (f", feuille « {self.sheet.name} »" if self.sheet else "")
        return "".join(ch if ch.isprintable() else "?" for ch in shown)

    def looks_like(self, role: str) -> bool:
        return role in self.lacks and len(self.lacks[role]) * 2 <= len(NEEDED[role])

    def closest(self) -> str | None:
        """The role it nearly fits, when it fits none."""
        close = [role for role in ROLES if self.looks_like(role) and not self.roles]
        return min(close, key=lambda role: len(self.lacks[role]), default=None)


class _CsvReader:
    """`csv.reader` with the separator that shows the most known headers, and lines of one length."""

    broken: dict[int, str] = {}  # noqa: RUF012 - a CSV cell is always usable: never filled
    width = 0

    def __init__(self, path: Path) -> None:
        text, self.note = decode(path.read_bytes())
        if text is None:
            raise UnreadableError(self.note or "le fichier n'est pas un texte lisible")
        self.text = text
        self.raw = self.cut(max(",;\t", key=self.score))

    def cut(self, mark: str) -> Iterator[list[str]]:
        return csv.reader(io.StringIO(self.text, newline=""), delimiter=mark)

    def score(self, mark: str) -> tuple[int, int]:
        lines = [[heading(cell) for cell in cells] for cells in islice(self.cut(mark), HEADER_WITHIN)]
        known = max((len(names.keys() & set(cells)) for cells in lines for names in NAMES.values()), default=0)
        return known, max(map(len, lines), default=0)  # without any known header, the most columns

    @property
    def line_num(self) -> int:
        return int(getattr(self.raw, "line_num", 0))

    def __iter__(self) -> _CsvReader:
        return self

    def __next__(self) -> list[str]:
        cells = next(self.raw)
        if self.width and len(cells) != self.width and any(cell.strip() for cell in cells):
            raise UnreadableError(f"ligne {self.line_num} : {len(cells)} cases au lieu de {self.width}")
        return cells


_Reader = _CsvReader | SheetReader


@contextmanager
def _opened(path: Path) -> Iterator[list[tuple[Sheet | None, _Reader]]]:
    """Each table of a file with its reader, or an UnreadableError."""
    if path.is_symlink() or not path.is_file():
        raise UnreadableError("ce doit être un vrai fichier, pas un raccourci ni un dossier")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise UnreadableError("fichier trop gros (50 Mo au maximum)")
    try:
        if path.suffix.lower() in SUFFIXES:
            with Workbook(path) as book:
                yield [(sheet, SheetReader(book, sheet)) for sheet in book.sheets]
        else:
            yield [(None, _CsvReader(path))]
    except csv.Error as exc:
        raise UnreadableError(_MALFORMED) from exc


def _filled(reader: _Reader) -> Iterator[list[str]]:
    return (cells for cells in reader if reader.broken or any(cell.strip() for cell in cells))


SAMPLES = 20


def _identify(table: Table, reader: _Reader, chosen: Chosen) -> Table:
    table.first = [(reader.line_num, cells) for cells in islice(_filled(reader), HEADER_WITHIN + SAMPLES)]
    names = {role: chosen.names(role) for role in NEEDED}
    given = {role: chosen.values(role, table.place) for role in NEEDED}
    for at, (line, cells) in enumerate(table.first[:HEADER_WITHIN]):
        for role, needed in NEEDED.items():
            known = {names[role].get(heading(cell)) for cell in cells}
            lacks = [
                labels[0] for column, labels in needed.items() if column not in known and column not in given[role]
            ]
            if not lacks:
                table.roles.append(role)
            elif lacks and (role not in table.lacks or len(lacks) < len(table.lacks[role])):
                table.lacks[role] = lacks
            else:
                continue
            table.nearest[role] = at
        if table.roles:
            table.header = line
            break
    return table


def _tables(path: Path, chosen: Chosen) -> list[Table]:
    if path.suffix.lower() in TO_XLSX:
        return [Table(path, why=TO_XLSX[path.suffix.lower()])]
    try:
        with _opened(path) as readers:
            return [
                Table(path, sheet, why="feuille masquée ; affichez-la si elle compte")
                if sheet and sheet.hidden
                else _identify(Table(path, sheet), reader, chosen)
                for sheet, reader in readers
            ]
    except UnreadableError as exc:
        return [Table(path, why=str(exc))]


def files(folder: Path) -> list[Path]:
    """The files that could hold a table. The working files of an open workbook are not among them."""
    wanted = (".csv", *SUFFIXES, *TO_XLSX)
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in wanted and not p.name.startswith((".", "~$")))


def survey(folder: Path, chosen: Chosen = KNOWN) -> list[Table]:
    """Every table of the folder, from its first lines only."""
    return [table for path in files(folder) for table in _tables(path, chosen)]


def choose(tables: list[Table], problems: list[Problem]) -> dict[str, Table]:
    """The table of each role. Every doubt about which table is which is a problem, never a choice."""
    used: dict[str, Table] = {}
    for role, title in ROLES.items():
        fit = [t for t in tables if role in t.roles]
        fitting = {t.path for t in fit}
        named = [
            t
            for t in tables
            if plain(t.path.stem) == title and t.path not in fitting and t.path.suffix.lower() not in TO_XLSX
        ]
        if named:
            problems += [_refusal(t, role) for t in named]
        elif len(fit) > 1:
            both = " et ".join(t.place for t in fit)
            problems.append(Problem(title, None, "", "", f"plusieurs tableaux possibles : {both} ; gardez-en un seul"))
        elif not fit:
            near = [t for t in tables if t.looks_like(role) and not t.roles] or [t for t in tables if t.why]
            columns = ", ".join(labels[0] for labels in NEEDED[role].values())
            problems.append(Problem(title, None, "", "", f"tableau introuvable ; il faut les colonnes : {columns}"))
            problems += [_refusal(t, role) for t in near]
        elif len(fit[0].roles) > 1:
            problems.append(Problem(fit[0].place, None, "", "", "ce tableau mélange deux rôles ; séparez-les"))
        else:
            used[role] = fit[0]
    if problems:
        problems[:] = dict.fromkeys(problems)  # one file can be the answer for two roles
        return {}
    return used


def find_tables(
    folder: Path, problems: list[Problem], notes: list[str], chosen: Chosen = KNOWN
) -> dict[str, list[Row]]:
    """The rows of each role, with what was used and what was not in `notes`."""
    tables = survey(folder, chosen)
    used = choose(tables, problems)
    if problems:
        return {}
    rows = {role: _load(table, role, chosen, problems, notes) for role, table in used.items()}
    for table in tables:
        if not table.roles:
            close = table.closest()
            lacks = f"ressemble aux {ROLES[close]}, sans : {', '.join(table.lacks[close])}" if close else ""
            notes.append(f"non utilisé : {table.place} ({table.why or lacks or 'autres colonnes'})")
    return rows


def _refusal(table: Table, role: str) -> Problem:
    lacks = table.lacks.get(role)
    empty = "le fichier ne contient aucune ligne ; remplissez-le avant de continuer"
    return Problem(
        table.place,
        None,
        "",
        "",
        table.why or (f"colonne(s) manquante(s) : {', '.join(lacks)}" if lacks else empty),
    )


def _load(table: Table, role: str, chosen: Chosen, problems: list[Problem], notes: list[str]) -> list[Row]:
    said: list[str] = []
    try:
        with _opened(table.path) as readers:
            reader = next(reader for sheet, reader in readers if sheet == table.sheet)
            rows = _rows(table, role, chosen, reader, said)
    except UnreadableError as exc:
        problems.append(Problem(table.place, None, "", "", str(exc)))
        return []
    notes.append(f"{ROLES[role]} : {table.place}, {len(rows)} ligne(s)")
    notes += [f"{table.place} : {text}" for text in said]
    return rows


def _is_total(cells: list[str]) -> bool:
    """`Total` and numbers only. A real line has at least a date or a currency."""
    texts = [cell.strip() for cell in cells if cell.strip() and not _FIGURES.fullmatch(cell.strip())]
    return len(texts) == 1 and _TOTAL.fullmatch(heading(texts[0])) is not None


def _same_for_all(role: str, given: Mapping[str, str]) -> list[str]:
    said = []
    for column, value in given.items():
        shown = f"{value[1:]} jour(s) après la facture" if value.startswith(AFTER_ISSUE) else value
        said.append(f"{NEEDED[role][column][0]} : {shown}, pour toutes les lignes, d'après votre choix")
    return said


def _after_sheet(reader: SheetReader, header: list[str], rows: list[Row], said: list[str]) -> None:
    """Merged cells and hidden lines are known only once the whole sheet is read."""
    known = {i for i, col in enumerate(header) if col}
    for at, column in reader.under_merge([row.line for row in rows], known):
        rows[at].broken[header[column]] = MERGED
    if reader.cells.hidden:
        said.append(f"{reader.cells.hidden} ligne(s) masquée(s) dans Excel, lue(s) comme les autres")


def _rows(table: Table, role: str, chosen: Chosen, reader: _Reader, said: list[str]) -> list[Row]:
    names, given = chosen.names(role), chosen.values(role, table.place)
    header: list[str] = []
    while reader.line_num != table.header:
        header = [names.get(heading(cell), "") for cell in next(reader)]
    if any(n > 1 for c, n in Counter(header).items() if c):
        raise UnreadableError("deux colonnes donnent la même information")
    if not given.keys().isdisjoint(header):
        raise UnreadableError("une colonne et une valeur unique donnent la même information")
    said += _same_for_all(role, given)
    if "" in header:
        said.append(f"{header.count('')} colonne(s) ignorée(s)")
    if isinstance(reader, _CsvReader) and reader.note:
        said.append(reader.note)
    reader.width = len(header)
    rows: list[Row] = []
    totals: list[int] = []
    for cells in _filled(reader):
        if _is_total(cells):
            totals.append(reader.line_num)
            continue
        if len(rows) >= MAX_DATA_ROWS:
            raise UnreadableError("trop de lignes (250 000 au maximum)")
        used = {**given, **{col: cell for col, cell in zip(header, cells, strict=True) if col}}
        broken = {header[i]: why for i, why in reader.broken.items() if i < len(header) and header[i]}
        rows.append(Row(role, reader.line_num, used, table.place, broken))
    if isinstance(reader, SheetReader):
        _after_sheet(reader, header, rows, said)
    if totals:
        said.append(f"ligne(s) de total ignorée(s) : {', '.join(map(str, totals))}")
    if not rows:
        raise UnreadableError("le fichier ne contient aucune ligne ; remplissez-le avant de continuer")
    return rows
