"""Turn a client's folder into the five contract files, with every problem, conversion and assumption."""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from engine.schema import load_contract, load_dataset

from . import convert
from .catalogue import ASSUMPTIONS, BY_CONTRACT, DEFAULT_POLICY, NO_OWNER, PAIRS, SOURCES, Column
from .french import explain
from .reading import Problem, RawTable, find, read

KEYS = {
    "crm_deals": ("deal_id", "D-", 4, "affaires"),
    "billing_invoices": ("invoice_id", "INV-", 5, "factures"),
    "bank_settlements": ("settlement_id", "STL-", 5, "paiements"),
}
REFERENCES = {"billing_invoices": ("deal_id", "crm_deals"), "bank_settlements": ("invoice_id", "billing_invoices")}


@dataclass
class Prepared:
    tables: dict[str, RawTable] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    keys: dict[str, dict[str, str]] = field(default_factory=dict)  # per kind: contract key -> client's key

    @property
    def replaced(self) -> bool:
        return any(new != old for kind in self.keys.values() for new, old in kind.items())

    def client_key(self, key: str | None) -> str:
        return next((kind[key] for kind in self.keys.values() if key in kind), key or "")

    def origin(self, contract_file: str, line: int) -> tuple[str, int]:
        """The client's file and line for a line of a prepared file (line 1 is the header)."""
        table = self.tables[contract_file.removesuffix(".csv")]
        return table.file, table.lines[line - 2]


def prepare(folder: Path, out: Path, as_of: date, dates: str | None = None) -> Prepared:
    done = Prepared()
    for source in SOURCES:
        path, why = find(folder, source)
        if path:
            table = read(path, source)
        else:
            table = RawTable(source, source.file)
            if why:
                table.reject(why)
            else:
                done.assumptions.append(ASSUMPTIONS[source.contract])
                if source.contract == "revops_policy":
                    names = [c.name for c in source.columns]
                    table.rows = [dict(zip(names, row, strict=True)) for row in DEFAULT_POLICY]
                    table.lines = list(range(2, len(table.rows) + 2))
        done.tables[source.contract] = table
        if not table.unusable:
            _fill(table, done, given=path is not None)
            _convert(table, dates)
        if table.notes:
            done.notes.append(f"{table.file} : {', '.join(dict.fromkeys(table.notes))}")
        if source.contract == "bank_settlements" and not table.unusable and not table.rows:
            done.assumptions.append("Aucun paiement fourni : toute facture notée payée ressort comme non encaissée.")
    _replace_keys(done)
    done.problems = [p for t in done.tables.values() for p in t.problems]
    _write(done, out)
    _engine_checks(done, out, as_of)
    order = {t.file: i for i, t in enumerate(done.tables.values())}
    done.problems.sort(key=lambda p: (order[p.file], p.line or 0, p.column))
    return done


def _drop_empty(table: RawTable) -> None:
    """An optional column left entirely empty is a missing one. A pair counts only when both are empty."""
    pair = PAIRS.get(table.source.contract, ())
    empty = {
        c.name
        for c in table.source.columns
        if c.default is not None and c.name in table.labels and not any(row[c.name] for row in table.rows)
    }
    if not empty.issuperset(pair):
        empty -= set(pair)
    for name in empty:
        del table.labels[name]


def _fill(table: RawTable, done: Prepared, *, given: bool) -> None:
    _drop_empty(table)
    for column in table.source.columns:
        if column.default is None or column.name in table.labels:
            continue
        if given and column.name in ASSUMPTIONS:
            done.assumptions.append(ASSUMPTIONS[column.name])
        for row in table.rows:
            row[column.name] = column.default
    if table.source.contract == "crm_deals":
        for row in table.rows:  # a label, never a figure: one missing name does not stop the report
            row["owner"] = row["owner"] or NO_OWNER


def _converter(table: RawTable, column: Column, dates: str | None) -> Callable[[str], str] | None:
    if column.kind == "date":
        values = [row[column.name] for row in table.rows]
        order = _day_order(table) or dates
        if any(convert.is_slash_date(v) for v in values) and order in (convert.DAY_FIRST, convert.MONTH_FIRST):
            shown = "jour/mois/année" if order == convert.DAY_FIRST else "mois/jour/année"
            table.notes.append(f"dates lues en {shown}")
        if any(convert.has_time(v) for v in values):
            table.notes.append("heures ignorées")
        return lambda raw: convert.iso_date(raw, order)
    if column.kind == "word":
        return lambda raw: convert.word(raw, f"{table.source.contract}.{column.name}")
    return {"amount": convert.amount, "number": convert.number}.get(column.kind)


def _day_order(table: RawTable) -> str | None:
    """One file has one date order, so every date column gives evidence for the others."""
    names = [c.name for c in table.source.columns if c.kind == "date"]
    return convert.day_order(row[n] for row in table.rows for n in names)


def _convert(table: RawTable, dates: str | None) -> None:
    converters = {c.name: _converter(table, c, dates) for c in table.source.columns}
    for row, line in zip(table.rows, table.lines, strict=True):
        for name, change in converters.items():
            if change is None or row[name] == "":
                continue  # an empty cell is the engine's to judge: some columns allow it
            try:
                row[name] = change(row[name])
            except convert.UnreadableError as exc:
                table.add(str(exc), line, table.labels.get(name, name), row[name])


def _replace_keys(done: Prepared) -> None:
    new_keys: dict[str, dict[str, str]] = {}
    for contract, (name, prefix, digits, shown) in KEYS.items():
        table = done.tables[contract]
        first: dict[str, int] = {}
        for row, line in zip(table.rows, table.lines, strict=True):
            key = row[name]
            if key and key in first:
                table.add(f"référence déjà utilisée à la ligne {first[key]}", line, table.labels[name], key)
            first.setdefault(key, line)
        first.pop("", None)
        if len(first) >= 10**digits:
            table.reject(f"plus de {10**digits - 1} {shown} : c'est trop pour un seul rapport")
        kept = all(re.fullmatch(rf"{prefix}[0-9]{{{digits}}}", key) for key in first)
        ordered = sorted(first)
        new_keys[contract] = {k: k if kept else f"{prefix}{i:0{digits}d}" for i, k in enumerate(ordered, 1)}
        done.keys[contract] = {new: old for old, new in new_keys[contract].items()}
    for contract, (name, target) in REFERENCES.items():
        table, targets = done.tables[contract], done.tables[target]
        for row, line in zip(table.rows, table.lines, strict=True):
            if row[name] and row[name] not in new_keys[target] and not targets.unusable:
                text = f"référence introuvable dans {targets.file}"
                table.add(text, line, table.labels[name], row[name])
            row[name] = new_keys[target].get(row[name], row[name])
    for contract, (name, *_rest) in KEYS.items():
        for row in done.tables[contract].rows:
            row[name] = new_keys[contract].get(row[name], row[name])


def _write(done: Prepared, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for contract, table in done.tables.items():
        names = [c["name"] for c in load_contract(contract)["columns"]]
        with (out / f"{contract}.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(names)
            writer.writerows([row[n] for n in names] for row in table.rows)


def _engine_checks(done: Prepared, out: Path, as_of: date) -> None:
    """The contract has the last word. Its anomalies are translated, unless the cell is already explained."""
    _, anomalies = load_dataset(out, as_of)
    known = {(p.file, p.line, p.column) for p in done.problems}
    for a in anomalies:
        contract = a.file.removesuffix(".csv")
        table = done.tables[contract]
        text = explain(a.expected)
        if table.unusable or text is None:
            continue  # the file itself is the problem, or this step already names the reference
        line = table.lines[a.row - 2] if a.row and a.row > 1 else None
        name = (a.column or "").split(",")[0]
        label = table.labels.get(name) or _label(contract, name)
        if (table.file, line, label) not in known:
            done.problems.append(Problem(table.file, line, label, a.value or "", text))


def _label(contract: str, name: str) -> str:
    return next((c.label for c in BY_CONTRACT[contract].columns if c.name == name), name)
