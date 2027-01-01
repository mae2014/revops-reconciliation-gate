"""Turn a client's folder into the five contract files, with every problem, conversion and assumption."""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from engine.schema import load_contract, load_dataset

from . import convert
from .catalogue import ASSUMPTIONS, BY_CONTRACT, DEFAULT_POLICY, NO_OWNER, PAIRS, SOURCES, Column
from .french import explain
from .reading import Problem, RawTable, find, read

KEYS = {
    "crm_deals": ("deal_id", "D-", 4),
    "billing_invoices": ("invoice_id", "INV-", 5),
    "bank_settlements": ("settlement_id", "STL-", 5),
}
LIMITS = {contract: 10**digits - 1 for contract, (_, _, digits) in KEYS.items()}  # of one engine run
REFERENCES = {"billing_invoices": ("deal_id", "crm_deals"), "bank_settlements": ("invoice_id", "billing_invoices")}


@dataclass
class Prepared:
    tables: dict[str, RawTable] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    keys: dict[str, dict[str, str]] = field(default_factory=dict)  # per kind: contract key -> client's key
    name: str = ""  # of a part, when the files are too large for one run
    parts: list[Prepared] = field(default_factory=list)  # what the engine reads: this, or its parts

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
    out.mkdir(parents=True, exist_ok=True)
    _check_keys(done)
    done.parts = split(done)
    done.problems = [p for t in done.tables.values() for p in t.problems]
    if len(done.parts) > 1:
        done.notes.append(f"Fichiers volumineux : contrôle fait en {len(done.parts)} parties, puis réuni")
    for part in done.parts:
        _replace_keys(part)
        _write(part, out / part.name)
        done.problems += _engine_checks(part, out / part.name, as_of, done.problems)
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
        if convert.swapped(values):
            table.add(convert.SWAPPED, None, table.labels[column.name])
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


def split(done: Prepared) -> list[Prepared]:
    """Whole deals, in the client's order, into as few parts as the contract limits allow. Often just one."""
    if all(len(done.tables[c].rows) <= LIMITS[c] for c in KEYS):
        return [done]
    _, invoices, payments = (done.tables[c] for c in KEYS)
    deal_of = {row["invoice_id"]: row["deal_id"] for row in invoices.rows}
    part_of = _places(done, Counter(r["deal_id"] for r in invoices.rows), _paid(payments, deal_of))
    if any(t.problems for t in done.tables.values()):
        return []  # nothing to run: these messages come first
    parts = [_part(done, n) for n in range(1, max(part_of.values()) + 1)]
    for contract in KEYS:
        table = done.tables[contract]
        for row, line in zip(table.rows, table.lines, strict=True):
            deal = row["deal_id"] if "deal_id" in row else deal_of.get(row["invoice_id"], "")
            if not deal and len(parts[-1].tables[contract].rows) >= LIMITS[contract]:
                parts.append(_part(done, len(parts) + 1))  # payments without an invoice go where there is room
            _put(parts[part_of[deal] - 1] if deal else parts[-1], contract, row, line)
    return parts


def _paid(payments: RawTable, deal_of: dict[str, str]) -> Counter[str]:
    return Counter(deal_of.get(row["invoice_id"], "") for row in payments.rows)


def _places(done: Prepared, invoices: Counter[str], payments: Counter[str]) -> dict[str, int]:
    """Deal -> part, filling one part before starting the next."""
    deals, limits = done.tables["crm_deals"], list(LIMITS.values())
    room, places, number = [0, 0, 0], {}, 0
    for row, line in sorted(zip(deals.rows, deals.lines, strict=True), key=lambda d: d[0]["deal_id"]):
        key = row["deal_id"]
        size = [1, invoices[key], payments[key]]
        if any(n > most for n, most in zip(size, limits, strict=True)):
            text = "trop de factures ou de paiements pour une seule affaire"
            deals.add(text, line, deals.labels["deal_id"], key)
        if any(n > r for n, r in zip(size, room, strict=True)):
            number, room = number + 1, limits
        room = [r - n for r, n in zip(room, size, strict=True)]
        places[key] = number
    return places


def _part(done: Prepared, number: int) -> Prepared:
    tables = {
        c: replace(t, rows=[], lines=[], problems=[]) if c in KEYS else replace(t, problems=[])
        for c, t in done.tables.items()
    }
    return Prepared(tables, name=f"P{number:02d}")


def _put(part: Prepared, contract: str, row: dict[str, str], line: int) -> None:
    part.tables[contract].rows.append(row)
    part.tables[contract].lines.append(line)


def _check_keys(done: Prepared) -> None:
    """Duplicates and unknown references, on the client's whole files."""
    known: dict[str, dict[str, int]] = {}
    for contract, (name, *_rest) in KEYS.items():
        table = done.tables[contract]
        first = known[contract] = {}
        for row, line in zip(table.rows, table.lines, strict=True):
            key = row[name]
            if key and key in first:
                table.add(f"référence déjà utilisée à la ligne {first[key]}", line, table.labels[name], key)
            first.setdefault(key, line)
        first.pop("", None)
    for contract, (name, target) in REFERENCES.items():
        table, targets = done.tables[contract], done.tables[target]
        for row, line in zip(table.rows, table.lines, strict=True):
            if row[name] and row[name] not in known[target] and not targets.unusable:
                text = f"référence introuvable dans {targets.file}"
                table.add(text, line, table.labels[name], row[name])


def _replace_keys(part: Prepared) -> None:
    """Contract keys, in the order of the client's own. Kept as they are when they all fit already."""
    new_keys: dict[str, dict[str, str]] = {}
    for contract, (name, prefix, digits) in KEYS.items():
        ordered = sorted({row[name] for row in part.tables[contract].rows} - {""})
        kept = not part.name and all(re.fullmatch(rf"{prefix}[0-9]{{{digits}}}", key) for key in ordered)
        new_keys[contract] = {k: k if kept else f"{prefix}{i:0{digits}d}" for i, k in enumerate(ordered, 1)}
        part.keys[contract] = {new: old for old, new in new_keys[contract].items()}
    for contract, (name, target) in REFERENCES.items():
        for row in part.tables[contract].rows:
            row[name] = new_keys[target].get(row[name], row[name])
    for contract, (name, *_rest) in KEYS.items():
        for row in part.tables[contract].rows:
            row[name] = new_keys[contract].get(row[name], row[name])


def _write(done: Prepared, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for contract, table in done.tables.items():
        names = [c["name"] for c in load_contract(contract)["columns"]]
        with (out / f"{contract}.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(names)
            writer.writerows([row[n] for n in names] for row in table.rows)


def _engine_checks(part: Prepared, out: Path, as_of: date, found: list[Problem]) -> list[Problem]:
    """The contract has the last word. Its anomalies are translated, unless the cell is already explained."""
    _, anomalies = load_dataset(out, as_of)
    known, more = {(p.file, p.line, p.column) for p in found}, []
    for a in anomalies:
        contract = a.file.removesuffix(".csv")
        table = part.tables[contract]
        text = explain(a.expected)
        if table.unusable or text is None:
            continue  # the file itself is the problem, or this step already names the reference
        line = table.lines[a.row - 2] if a.row and a.row > 1 else None
        name = (a.column or "").split(",")[0]
        label = table.labels.get(name) or _label(contract, name)
        if (table.file, line, label) not in known:
            more.append(Problem(table.file, line, label, a.value or "", text))
    return more


def _label(contract: str, name: str) -> str:
    return next((c.label for c in BY_CONTRACT[contract].columns if c.name == name), name)
