"""Read a client's CSV file: encoding, separator, header. The file is never written to."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .catalogue import PAIRS, Column, Source, plain

# A report on no deal or no invoice would say "nothing to report", which would be false comfort.
# A client file can be larger than one engine run: see "Large volumes" in docs/onboarding.md.
MAX_DATA_ROWS = 1_500_000
MAX_FILE_BYTES = 300 * 1024 * 1024
MUST_HAVE_ROWS = {"crm_deals", "billing_invoices"}


@dataclass(frozen=True)
class Problem:
    file: str
    line: int | None
    column: str
    value: str
    text: str


@dataclass
class RawTable:
    """Rows by contract column name, with the client's line number and header for each."""

    source: Source
    file: str
    rows: list[dict[str, str]] = field(default_factory=list)
    lines: list[int] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    unusable: bool = False  # the file as a whole could not be read

    def add(self, text: str, line: int | None = None, column: str = "", value: str = "") -> None:
        self.problems.append(Problem(self.file, line, column, value, text))

    def reject(self, text: str) -> RawTable:
        self.add(text)
        self.unusable = True
        self.rows, self.lines = [], []  # a file half read is not read
        return self


def find(folder: Path, source: Source) -> tuple[Path | None, str | None]:
    """The client's file, under its French or its contract name; or why there is none."""
    names = (source.file, f"{source.contract}.csv")
    present = [folder / n for n in names if (folder / n).is_symlink() or (folder / n).exists()]
    if len(present) > 1:
        return None, f"{names[0]} et {names[1]} sont tous les deux là ; gardez-en un seul"
    if present:
        return present[0], None
    if any((folder / Path(n).with_suffix(ext)).exists() for n in names for ext in (".xlsx", ".xls")):
        return None, "fichier Excel trouvé ; dans Excel : Fichier > Enregistrer sous > CSV UTF-8"
    return None, None if source.optional else "fichier manquant"


def decode(raw: bytes) -> tuple[str | None, str | None]:
    if raw.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        return None, "c'est un classeur Excel renommé ; dans Excel : Fichier > Enregistrer sous > CSV UTF-8"
    options = [("utf-16", "encodage UTF-16")] if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else []
    for encoding, note in [
        *options,
        ("utf-8-sig", None),
        ("cp1252", "encodage Windows (vérifiez les accents)"),
    ]:
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        return (None, "le fichier n'est pas un texte lisible") if "\x00" in text else (text, note)
    return None, "le fichier n'est pas un texte lisible"


def _separator(text: str, names: dict[str, Column]) -> str:
    def score(mark: str) -> int:
        header = next(csv.reader(io.StringIO(text, newline=""), delimiter=mark), [])
        return sum(plain(cell) in names for cell in header)

    return max((",", ";", "\t"), key=score)


def _header(table: RawTable, header: list[str], names: dict[str, Column]) -> list[Column | None]:
    found = [names.get(plain(cell)) for cell in header]
    ignored = [cell.strip() for cell, col in zip(header, found, strict=True) if col is None and cell.strip()]
    if ignored:
        table.notes.append(f"{len(ignored)} colonne(s) ignorée(s)")
    for cell, col in zip(header, found, strict=True):
        if col is None:
            continue
        if col.name in table.labels:
            table.add(f"deux colonnes donnent la même information : {table.labels[col.name]} et {cell.strip()}", 1)
        table.labels[col.name] = cell.strip()
    missing = [c.label for c in table.source.columns if c.default is None and c.name not in table.labels]
    pair = PAIRS.get(table.source.contract, ())
    if any(p in table.labels for p in pair):
        missing += [table.source.column(p).label for p in pair if p not in table.labels]
    if missing:
        table.add(f"colonne(s) manquante(s) : {', '.join(missing)}", 1)
    table.unusable = bool(table.problems)
    return found


def read(path: Path, source: Source) -> RawTable:
    table = RawTable(source, path.name)
    if path.is_symlink() or not path.is_file():
        return table.reject("ce doit être un vrai fichier, pas un raccourci ni un dossier")
    if path.stat().st_size > MAX_FILE_BYTES:
        return table.reject("fichier trop gros (300 Mo au maximum)")
    text, note = decode(path.read_bytes())
    if text is None:
        return table.reject(note or "le fichier n'est pas un texte lisible")
    if note:
        table.notes.append(note)
    names = {plain(n): c for c in source.columns for n in (c.name, c.label)}
    mark = _separator(text, names)
    if mark != ",":
        shown = {";": "point-virgule", "\t": "tabulation"}[mark]
        table.notes.append(f"séparateur {shown}")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=mark)
    try:
        _rows(table, reader, names)
    except csv.Error:
        return table.reject("le fichier est mal formé, souvent à cause d'un guillemet jamais refermé")
    if source.contract in MUST_HAVE_ROWS and not table.rows and not table.problems:
        return table.reject("le fichier ne contient aucune ligne ; remplissez-le avant de continuer")
    return table


def _rows(table: RawTable, reader: Any, names: dict[str, Column]) -> None:
    header: list[str] = next(reader, [])
    if not any(cell.strip() for cell in header):
        table.reject("le fichier est vide ; la première ligne doit contenir les noms des colonnes")
        return
    columns = _header(table, header, names)
    if table.unusable:
        return
    same: dict[str, str] = {}  # names, dates and statuses repeat: each text is kept once in memory
    for raw in reader:
        if not any(cell.strip() for cell in raw):
            continue  # a spreadsheet often exports empty lines at the end
        if len(table.rows) >= MAX_DATA_ROWS:
            table.reject("trop de lignes (1 500 000 au maximum)")
            return
        if len(raw) != len(header):
            table.add(
                f"{len(raw)} cases au lieu de {len(header)} ; un séparateur est en trop ou manque", reader.line_num
            )
            continue
        table.rows.append(
            {c.name: same.setdefault(text := cell.strip(), text) for c, cell in zip(columns, raw, strict=True) if c}
        )
        table.lines.append(reader.line_num)
