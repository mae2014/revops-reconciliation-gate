"""Blocking validation of the four input files against their contracts.

`load_dataset(data_dir)` returns either a fully typed `Dataset` and an empty anomaly list, or
`None` and every anomaly found. Rules never run on a dataset that failed validation.

Money and percentages are parsed into `decimal.Decimal` from their text form; `float` is never
used. Files are opened read-only.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
FILE_ORDER = ("crm_deals", "billing_invoices", "bank_settlements", "revops_policy", "fx_rates")

# Resource limits, checked before parsing (denial-of-service guard).
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_DATA_ROWS = 250_000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INT_RE = re.compile(r"^-?\d+$")
_DEC_RE = re.compile(r"^-?\d+(\.\d+)?$")

# Units each policy key must carry, and whether its value must be a whole number.
POLICY_UNITS = {
    "max_discount_pct_without_approval": ("percent", False),
    "max_days_close_to_invoice": ("days", True),
    "dunning_critical_attempts": ("attempts", True),
    "dunning_critical_days_past_due": ("days", True),
    "amount_tolerance": ("currency_amount", False),
    "fx_tolerance_pct": ("percent", False),
}


class ContractError(RuntimeError):
    """A contract file itself is unusable (programming or packaging error, not bad data)."""


@dataclass(frozen=True)
class Anomaly:
    file: str
    row: int | None
    column: str | None
    value: str | None
    expected: str

    def to_dict(self) -> dict[str, Any]:
        return {"file": self.file, "row": self.row, "column": self.column, "value": self.value,
                "expected": self.expected}


@dataclass
class Table:
    name: str
    file: str
    rows: list[dict[str, Any]] = field(default_factory=list)  # valid rows; each carries "_line"
    rejected: list[dict[str, Any]] = field(default_factory=list)  # rows with anomalies, kept for key lookups


@dataclass
class Dataset:
    deals: Table
    invoices: Table
    settlements: Table
    policy: Table
    fx: Table

    @property
    def deals_by_id(self) -> dict[str, dict]:
        return {r["deal_id"]: r for r in self.deals.rows}


# ---------------------------------------------------------------------------------------------
# contracts
# ---------------------------------------------------------------------------------------------
def load_contract(name: str, contracts_dir: Path = CONTRACTS_DIR) -> dict:
    path = contracts_dir / f"{name}.contract.json"
    try:
        with path.open("r", encoding="utf-8") as f:
            contract = json.load(f, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise ContractError(f"contract {path.name} unreadable: {exc}") from exc
    unknown = {r["id"] for r in contract.get("row_rules", [])} - set(ROW_RULES)
    if unknown:
        raise ContractError(f"contract {path.name} declares unimplemented row rules: {sorted(unknown)}")
    return contract


def _reject_constant(token: str):
    raise ValueError(f"non-standard JSON constant {token!r}")


# ---------------------------------------------------------------------------------------------
# cell parsing
# ---------------------------------------------------------------------------------------------
def _parse_cell(raw: str, spec: dict) -> tuple[Any, str | None]:
    """Return (typed value, None) or (None, expected-description)."""
    t = spec["type"]
    if raw == "":
        return (None, None) if not spec.get("required") else (None, "a non-empty value")
    if t == "string":
        if spec.get("formula_safe") and raw.startswith(FORMULA_PREFIXES):
            return None, "text not starting with =, +, -, @, tab or carriage return (formula injection)"
        if "max_length" in spec and len(raw) > spec["max_length"]:
            return None, f"at most {spec['max_length']} characters"
        if "pattern" in spec and not re.fullmatch(spec["pattern"], raw):
            return None, f"text matching {spec['pattern']}"
        return raw, None
    if t == "enum":
        if raw not in spec["values"]:
            return None, "one of " + ", ".join(spec["values"])
        return raw, None
    if t == "date":
        if not _DATE_RE.match(raw):
            return None, "a date in YYYY-MM-DD format"
        try:
            return date.fromisoformat(raw), None
        except ValueError:
            return None, "a valid calendar date in YYYY-MM-DD format"
    if t == "integer":
        if not _INT_RE.match(raw):
            return None, "a whole number"
        value = int(raw)
        return _bounded(Decimal(value), spec, value)
    if t == "decimal":
        if not _DEC_RE.match(raw):
            return None, "a decimal number with a dot separator"
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        if "scale" in spec and decimals > spec["scale"]:
            return None, f"a decimal number with at most {spec['scale']} decimals"
        try:
            value = Decimal(raw)
        except InvalidOperation:  # pragma: no cover - regex already guards
            return None, "a decimal number"
        return _bounded(value, spec, value)
    raise ContractError(f"unknown column type {t!r}")


def _bounded(num: Decimal, spec: dict, value: Any) -> tuple[Any, str | None]:
    if "min" in spec and num < Decimal(str(spec["min"])):
        return None, f"a value >= {spec['min']}"
    if "max" in spec and num > Decimal(str(spec["max"])):
        return None, f"a value <= {spec['max']}"
    return value, None


# ---------------------------------------------------------------------------------------------
# row rules (ids declared in contracts)
# ---------------------------------------------------------------------------------------------
def _deal_r1(r: dict) -> tuple[str, str] | None:
    if r.get("stage") == "closed_won" and r.get("contracted_mrr") is not None and r["contracted_mrr"] <= 0:
        return "contracted_mrr", "contracted_mrr > 0 when stage = closed_won (DEAL-R1)"
    return None


def _inv_r1(r: dict) -> tuple[str, str] | None:
    if r.get("due_date") and r.get("issue_date") and r["due_date"] < r["issue_date"]:
        return "due_date", "due_date on or after issue_date (INV-R1)"
    return None


def _inv_r2(r: dict) -> tuple[str, str] | None:
    if r.get("status") == "failed" and not r.get("last_failure_reason"):
        return "last_failure_reason", "a failure reason when status = failed (INV-R2)"
    return None


def _stl_r1(r: dict) -> tuple[str, str] | None:
    if (r.get("instructed_currency") is None) != (r.get("instructed_amount") is None):
        return "instructed_amount", "instructed_currency and instructed_amount both present or both empty (STL-R1)"
    return None


def _stl_r2(r: dict) -> tuple[str, str] | None:
    if (r.get("instructed_currency") is not None and r["instructed_currency"] == r.get("currency")
            and r.get("instructed_amount") is not None and r["instructed_amount"] != r.get("settled_amount")):
        return "instructed_amount", "instructed_amount = settled_amount when instructed_currency = currency (STL-R2)"
    return None


ROW_RULES: dict[str, Callable[[dict], tuple[str, str] | None] | None] = {
    "DEAL-R1": _deal_r1,
    "INV-R1": _inv_r1,
    "INV-R2": _inv_r2,
    "STL-R1": _stl_r1,
    "STL-R2": _stl_r2,
    "POL-R1": None,  # table-level, see _policy_checks
}


# ---------------------------------------------------------------------------------------------
# file validation
# ---------------------------------------------------------------------------------------------
def _read_text(path: Path, fname: str, out: list[Anomaly]) -> str | None:
    if path.is_symlink():
        out.append(Anomaly(fname, None, None, None, "a regular file, not a symbolic link"))
        return None
    if not path.is_file():
        out.append(Anomaly(fname, None, None, None, "the file to be present"))
        return None
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        out.append(Anomaly(fname, None, None, str(size), f"a file of at most {MAX_FILE_BYTES} bytes"))
        return None
    with path.open("rb") as f:  # read-only, binary: decoding is checked explicitly below
        raw = f.read(MAX_FILE_BYTES + 1)
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        out.append(Anomaly(fname, None, None, None, f"UTF-8 encoded text (invalid byte at offset {exc.start})"))
        return None


def validate_table(name: str, data_dir: Path, contract: dict) -> tuple[Table, list[Anomaly]]:
    fname = contract["file"]
    out: list[Anomaly] = []
    table = Table(name, fname)
    text = _read_text(data_dir / fname, fname, out)
    if text is None:
        return table, out
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    if not header:
        out.append(Anomaly(fname, 1, None, None, "a header row"))
        return table, out
    specs = {c["name"]: c for c in contract["columns"]}
    seen: set[str] = set()
    for col in header:
        if col in seen:
            out.append(Anomaly(fname, 1, col, col, "each column name once"))
        seen.add(col)
        if col not in specs:
            out.append(Anomaly(fname, 1, col, col, "no column outside the contract"))
    for col in specs:
        if col not in seen:
            out.append(Anomaly(fname, 1, col, None, "this required column in the header"))
    if out:
        return table, out

    pk_seen: dict[tuple, int] = {}
    rules = [ROW_RULES[r["id"]] for r in contract.get("row_rules", []) if ROW_RULES[r["id"]]]
    for n, raw_row in enumerate(reader, 1):
        line = reader.line_num
        if n > MAX_DATA_ROWS:
            out.append(Anomaly(fname, line, None, None, f"at most {MAX_DATA_ROWS} data rows"))
            break
        if len(raw_row) != len(header):
            out.append(Anomaly(fname, line, None, None, f"{len(header)} fields, found {len(raw_row)}"))
            continue
        row: dict[str, Any] = {"_line": line}
        ok = True
        for col, raw in zip(header, raw_row):
            value, expected = _parse_cell(raw, specs[col])
            if expected:
                out.append(Anomaly(fname, line, col, raw, expected))
                ok = False
            row[col] = value
        key = tuple(row[c] for c in contract["primary_key"])
        if None not in key:
            if key in pk_seen:
                out.append(Anomaly(fname, line, ",".join(contract["primary_key"]), "|".join(map(str, key)),
                                   f"a unique primary key (already used on row {pk_seen[key]})"))
                ok = False
            else:
                pk_seen[key] = line
        for rule in rules:
            hit = rule(row)
            if hit:
                col, expected = hit
                out.append(Anomaly(fname, line, col, _text(row.get(col)), expected))
                ok = False
        (table.rows if ok else table.rejected).append(row)
    return table, out


def _text(v: Any) -> str | None:
    return None if v is None else str(v)


def _policy_checks(table: Table, contract: dict) -> list[Anomaly]:
    out: list[Anomaly] = []
    keys = [r["policy_key"] for r in table.rows]
    for key in contract.get("required_keys", []):
        if keys.count(key) != 1:
            out.append(Anomaly(table.file, None, "policy_key", key,
                               f"policy key {key} exactly once (POL-R1), found {keys.count(key)}"))
    for r in table.rows:
        unit, whole = POLICY_UNITS[r["policy_key"]]
        if r["unit"] != unit:
            out.append(Anomaly(table.file, r["_line"], "unit", r["unit"], f"unit {unit} for {r['policy_key']}"))
        if whole and r["value"] != r["value"].to_integral_value():
            out.append(Anomaly(table.file, r["_line"], "value", str(r["value"]),
                               f"a whole number of {unit} for {r['policy_key']}"))
    return out


def _foreign_keys(tables: dict[str, Table], contracts: dict[str, dict]) -> list[Anomaly]:
    out: list[Anomaly] = []
    for name, contract in contracts.items():
        for fk in contract.get("foreign_keys", []):
            ref_table, ref_col = fk["references"].split(".")
            # a referenced row that is itself invalid is already reported: do not report it twice
            targets = {r[ref_col] for r in tables[ref_table].rows + tables[ref_table].rejected}
            for r in tables[name].rows:
                v = r[fk["column"]]
                if v is None and fk.get("nullable"):
                    continue
                if v not in targets:
                    out.append(Anomaly(contract["file"], r["_line"], fk["column"], _text(v),
                                       f"an existing {fk['references']}"))
    return out


def _fx_coverage(tables: dict[str, Table], as_of: date) -> list[Anomaly]:
    """FX-R1 and FX-R2: every rate the run needs must exist. Fail closed otherwise."""
    have = {(r["rate_date"], r["quote_currency"]) for r in tables["fx_rates"].rows}
    used = {r["currency"] for r in tables["crm_deals"].rows} | {r["currency"] for r in tables["billing_invoices"].rows} \
        | {r["currency"] for r in tables["bank_settlements"].rows} \
        | {r["instructed_currency"] for r in tables["bank_settlements"].rows if r["instructed_currency"]}
    needed: set[tuple[date, str, str]] = {(as_of, c, "FX-R1") for c in used if c != "EUR"}
    for r in tables["bank_settlements"].rows:
        if r["status"] == "settled" and r["instructed_currency"] and r["instructed_currency"] != r["currency"]:
            needed |= {(r["settlement_date"], c, "FX-R2") for c in (r["currency"], r["instructed_currency"])
                       if c != "EUR"}
    return [Anomaly("fx_rates.csv", None, "rate_date", day.isoformat(), f"a EUR/{ccy} rate on {day} ({rule})")
            for day, ccy, rule in sorted(needed) if (day, ccy) not in have]


def load_dataset(data_dir: Path | str, as_of: date | None = None,
                 contracts_dir: Path = CONTRACTS_DIR) -> tuple[Dataset | None, list[Anomaly]]:
    data_dir = Path(data_dir)
    contracts = {n: load_contract(n, contracts_dir) for n in FILE_ORDER}
    tables: dict[str, Table] = {}
    anomalies: list[Anomaly] = []
    for name in FILE_ORDER:
        table, errs = validate_table(name, data_dir, contracts[name])
        tables[name] = table
        anomalies += errs
    file_errors = {a.file for a in anomalies}
    anomalies += _policy_checks(tables["revops_policy"], contracts["revops_policy"]) \
        if contracts["revops_policy"]["file"] not in file_errors or tables["revops_policy"].rows else []
    anomalies += _foreign_keys(tables, contracts)
    if as_of is not None and not anomalies:
        anomalies += _fx_coverage(tables, as_of)
    anomalies.sort(key=lambda a: (FILE_ORDER.index(_name_of(a.file, contracts)), a.row or 0, a.column or "",
                                  a.expected))
    if anomalies:
        return None, anomalies
    return Dataset(tables["crm_deals"], tables["billing_invoices"], tables["bank_settlements"],
                   tables["revops_policy"], tables["fx_rates"]), []


def _name_of(fname: str, contracts: dict[str, dict]) -> str:
    return next(n for n, c in contracts.items() if c["file"] == fname)
