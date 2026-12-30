"""Open the three tables and give their rows by column. The rules are in docs/onboarding-ledgers.md."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from engine.schema import MAX_DATA_ROWS, MAX_FILE_BYTES

from .catalogue import plain
from .convert import UnreadableError
from .reading import Problem, decode

CONTRACTS, INVOICES, RECEIPTS = "contrats.csv", "factures.csv", "paiements.csv"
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


@dataclass(slots=True)
class Row:
    file: str
    line: int
    cells: dict[str, str]

    def __getitem__(self, column: str) -> str:
        return self.cells.get(column, "").strip()


def open_table(path: Path, problems: list[Problem], notes: list[str]) -> list[Row]:
    def refuse(text: str, line: int | None = None) -> list[Row]:
        problems.append(Problem(path.name, line, "", "", text))
        return []

    if path.is_symlink() or not path.is_file():
        excel = any(path.with_suffix(ext).exists() for ext in (".xlsx", ".xls"))
        return refuse(
            "fichier Excel trouvé ; dans Excel : Fichier > Enregistrer sous > CSV UTF-8"
            if excel
            else "fichier manquant"
        )
    if path.stat().st_size > MAX_FILE_BYTES:
        return refuse("fichier trop gros (50 Mo au maximum)")
    text, note = decode(path.read_bytes())
    if text is None:
        return refuse(note or "le fichier n'est pas un texte lisible")
    if note:
        notes.append(f"{path.name} : {note}")
    names = {
        plain(label): col for cols in (NEEDED, OPTIONAL) for col, labels in cols[path.name].items() for label in labels
    }

    def score(mark: str) -> int:
        return sum(plain(cell) in names for cell in next(csv.reader(io.StringIO(text), delimiter=mark), []))

    try:
        return _rows(
            path.name, csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=score)), names, notes
        )
    except csv.Error:
        return refuse("le fichier est mal formé, souvent à cause d'un guillemet jamais refermé")
    except UnreadableError as exc:
        return refuse(str(exc))


def _rows(file: str, reader: Any, names: dict[str, str], notes: list[str]) -> list[Row]:
    header = [names.get(plain(cell), "") for cell in next(reader, [])]
    twice = [c for c, n in Counter(header).items() if c and n > 1]
    missing = [labels[0] for col, labels in NEEDED[file].items() if col not in header]
    if twice:
        raise UnreadableError("deux colonnes donnent la même information")
    if missing:
        raise UnreadableError(f"colonne(s) manquante(s) : {', '.join(missing)}")
    if "" in header:
        notes.append(f"{file} : {header.count('')} colonne(s) ignorée(s)")
    rows: list[Row] = []
    for cells in reader:
        line = reader.line_num
        if not any(cell.strip() for cell in cells):
            continue
        if len(cells) != len(header):
            raise UnreadableError(f"ligne {line} : {len(cells)} cases au lieu de {len(header)}")
        if len(rows) >= MAX_DATA_ROWS:
            raise UnreadableError("trop de lignes (250 000 au maximum)")
        rows.append(Row(file, line, {col: cell for col, cell in zip(header, cells, strict=True) if col}))
    if not rows:
        raise UnreadableError("le fichier ne contient aucune ligne ; remplissez-le avant de continuer")
    return rows
