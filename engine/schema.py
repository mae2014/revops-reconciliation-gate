"""Blocking validation of the five input files against their contracts.

`load_dataset(data_dir, as_of)` returns either a fully typed `Dataset` and an empty anomaly list,
or `None` and every anomaly found. Rules never run on a dataset that failed validation
(fail-closed).

Money and percentages are parsed into `decimal.Decimal` from their text form; `float` is never
used. Files are opened read-only, and their size and row count are bounded before parsing.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn

Row = dict[str, Any]
Spec = dict[str, Any]
Contract = dict[str, Any]
Parsed = tuple[Any, str | None]  # (typed value, None) or (None, what was expected)
RowRule = Callable[[Row], tuple[str, str] | None]

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
FILE_ORDER = ("crm_deals", "billing_invoices", "bank_settlements", "revops_policy", "fx_rates")

# Resource limits, checked before parsing (denial-of-service guard).
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_DATA_ROWS = 250_000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INT_RE = re.compile(r"-?[0-9]+")
_DEC_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")
# ASCII digits only and fullmatch: "\d" would accept other scripts' digits and "$" a trailing newline.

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
        return {
            "file": self.file,
            "row": self.row,
            "column": self.column,
            "value": self.value,
            "expected": self.expected,
        }


@dataclass
class Table:
    name: str
    file: str
    rows: list[Row] = field(default_factory=list)  # valid rows; each carries "_line"
    rejected: list[Row] = field(default_factory=list)  # rows with anomalies, kept for key lookups


@dataclass
class Dataset:
    deals: Table
    invoices: Table
    settlements: Table
    policy: Table
    fx: Table

    @property
    def deals_by_id(self) -> dict[str, Row]:
        return {r["deal_id"]: r for r in self.deals.rows}


# ---------------------------------------------------------------------------------------------
# contracts
# ---------------------------------------------------------------------------------------------
def load_contract(name: str, contracts_dir: Path = CONTRACTS_DIR) -> Contract:
    path = contracts_dir / f"{name}.contract.json"
    try:
        with path.open("r", encoding="utf-8") as f:
            contract: Contract = json.load(f, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise ContractError(f"contract {path.name} unreadable: {exc}") from exc
    unknown = {r["id"] for r in contract.get("row_rules", [])} - set(ROW_RULES)
    if unknown:
        raise ContractError(f"contract {path.name} declares unimplemented row rules: {sorted(unknown)}")
    return contract


def _reject_constant(token: str) -> NoReturn:
    raise ValueError(f"non-standard JSON constant {token!r}")


# ---------------------------------------------------------------------------------------------
# cell parsing: one parser per column type
# ---------------------------------------------------------------------------------------------
def _bounded(num: Decimal, spec: Spec, value: Any) -> Parsed:
    if "min" in spec and num < Decimal(str(spec["min"])):
        return None, f"a value >= {spec['min']}"
    if "max" in spec and num > Decimal(str(spec["max"])):
        return None, f"a value <= {spec['max']}"
    return value, None


def _parse_string(raw: str, spec: Spec) -> Parsed:
    if spec.get("formula_safe") and raw.startswith(FORMULA_PREFIXES):
        return None, "text not starting with =, +, -, @, tab or carriage return (formula injection)"
    if "max_length" in spec and len(raw) > spec["max_length"]:
        return None, f"at most {spec['max_length']} characters"
    if "pattern" in spec and not re.fullmatch(spec["pattern"], raw):
        return None, f"text matching {spec['pattern']}"
    return raw, None


def _parse_enum(raw: str, spec: Spec) -> Parsed:
    if raw not in spec["values"]:
        return None, "one of " + ", ".join(spec["values"])
    return raw, None


def _parse_date(raw: str, spec: Spec) -> Parsed:
    if not _DATE_RE.fullmatch(raw):
        return None, "a date in YYYY-MM-DD format"
    try:
        return date.fromisoformat(raw), None
    except ValueError:
        return None, "a valid calendar date in YYYY-MM-DD format"


def _negative_zero(raw: str) -> bool:
    return raw.startswith("-") and not raw.strip("-0.")


def _parse_integer(raw: str, spec: Spec) -> Parsed:
    if not _INT_RE.fullmatch(raw) or _negative_zero(raw):
        return None, "a whole number"
    value = int(raw)
    return _bounded(Decimal(value), spec, value)


def _parse_decimal(raw: str, spec: Spec) -> Parsed:
    # The regex admits only digits with an optional dot part, so Decimal() cannot fail below
    # and never sees exponents, NaN or Infinity.
    if not _DEC_RE.fullmatch(raw) or _negative_zero(raw):
        return None, "a decimal number with a dot separator"
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    if "scale" in spec and decimals > spec["scale"]:
        return None, f"a decimal number with at most {spec['scale']} decimals"
    value = Decimal(raw)
    return _bounded(value, spec, value)


_PARSERS: dict[str, Callable[[str, Spec], Parsed]] = {
    "string": _parse_string,
    "enum": _parse_enum,
    "date": _parse_date,
    "integer": _parse_integer,
    "decimal": _parse_decimal,
}


def _parse_cell(raw: str, spec: Spec) -> Parsed:
    """Return (typed value, None) or (None, expected-description)."""
    parser = _PARSERS.get(spec["type"])
    if parser is None:
        raise ContractError(f"unknown column type {spec['type']!r}")
    if raw == "":
        return (None, None) if not spec.get("required") else (None, "a non-empty value")
    return parser(raw, spec)


# ---------------------------------------------------------------------------------------------
# row rules (ids declared in contracts)
# ---------------------------------------------------------------------------------------------
def _deal_r1(r: Row) -> tuple[str, str] | None:
    if r.get("stage") == "closed_won" and r.get("contracted_mrr") is not None and r["contracted_mrr"] <= 0:
        return "contracted_mrr", "contracted_mrr > 0 when stage = closed_won (DEAL-R1)"
    return None


def _inv_r1(r: Row) -> tuple[str, str] | None:
    if r.get("due_date") and r.get("issue_date") and r["due_date"] < r["issue_date"]:
        return "due_date", "due_date on or after issue_date (INV-R1)"
    return None


def _inv_r2(r: Row) -> tuple[str, str] | None:
    if r.get("status") == "failed" and not r.get("last_failure_reason"):
        return "last_failure_reason", "a failure reason when status = failed (INV-R2)"
    return None


def _stl_r1(r: Row) -> tuple[str, str] | None:
    if (r.get("instructed_currency") is None) != (r.get("instructed_amount") is None):
        return "instructed_amount", "instructed_currency and instructed_amount both present or both empty (STL-R1)"
    return None


def _stl_r2(r: Row) -> tuple[str, str] | None:
    if (
        r.get("instructed_currency") is not None
        and r["instructed_currency"] == r.get("currency")
        and r.get("instructed_amount") is not None
        and r["instructed_amount"] != r.get("settled_amount")
    ):
        return "instructed_amount", "instructed_amount = settled_amount when instructed_currency = currency (STL-R2)"
    return None


ROW_RULES: dict[str, RowRule | None] = {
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


def _check_header(header: list[str], specs: dict[str, Spec], fname: str) -> list[Anomaly]:
    out: list[Anomaly] = []
    seen: set[str] = set()
    for col in header:
        if col in seen:
            out.append(Anomaly(fname, 1, col, col, "each column name once"))
        seen.add(col)
        if col not in specs:
            out.append(Anomaly(fname, 1, col, col, "no column outside the contract"))
    out.extend(Anomaly(fname, 1, col, None, "this required column in the header") for col in specs if col not in seen)
    return out


@dataclass
class _RowChecker:
    """Validates data rows one by one: cells, primary key uniqueness, then row rules."""

    fname: str
    header: list[str]
    specs: dict[str, Spec]
    primary_key: list[str]
    rules: list[RowRule]
    pk_seen: dict[tuple[Any, ...], int] = field(default_factory=dict)

    def check(self, raw_row: list[str], line: int, out: list[Anomaly]) -> tuple[Row, bool]:
        row: Row = {"_line": line}
        ok = True
        for col, raw in zip(self.header, raw_row, strict=True):  # lengths were checked by the caller
            value, expected = _parse_cell(raw, self.specs[col])
            if expected:
                out.append(Anomaly(self.fname, line, col, raw, expected))
                ok = False
            row[col] = value
        ok &= self._check_primary_key(row, line, out)
        for rule in self.rules:
            hit = rule(row)
            if hit:
                col, expected = hit
                out.append(Anomaly(self.fname, line, col, _text(row.get(col)), expected))
                ok = False
        return row, ok

    def _check_primary_key(self, row: Row, line: int, out: list[Anomaly]) -> bool:
        key = tuple(row[c] for c in self.primary_key)
        if None in key:
            return True  # a missing key part is already reported as a required-value anomaly
        if key in self.pk_seen:
            out.append(
                Anomaly(
                    self.fname,
                    line,
                    ",".join(self.primary_key),
                    "|".join(map(str, key)),
                    f"a unique primary key (already used on row {self.pk_seen[key]})",
                )
            )
            return False
        self.pk_seen[key] = line
        return True


def validate_table(name: str, data_dir: Path, contract: Contract) -> tuple[Table, list[Anomaly]]:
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
    specs: dict[str, Spec] = {c["name"]: c for c in contract["columns"]}
    out.extend(_check_header(header, specs, fname))
    if out:
        return table, out

    rules = [rule for r in contract.get("row_rules", []) if (rule := ROW_RULES[r["id"]]) is not None]
    checker = _RowChecker(fname, header, specs, contract["primary_key"], rules)
    for n, raw_row in enumerate(reader, 1):
        line = reader.line_num
        if n > MAX_DATA_ROWS:
            out.append(Anomaly(fname, line, None, None, f"at most {MAX_DATA_ROWS} data rows"))
            break
        if len(raw_row) != len(header):
            out.append(Anomaly(fname, line, None, None, f"{len(header)} fields, found {len(raw_row)}"))
            continue
        row, ok = checker.check(raw_row, line, out)
        (table.rows if ok else table.rejected).append(row)
    return table, out


def _text(v: Any) -> str | None:
    return None if v is None else str(v)


def _policy_checks(table: Table, contract: Contract) -> list[Anomaly]:
    keys = [r["policy_key"] for r in table.rows]
    out = [
        Anomaly(
            table.file,
            None,
            "policy_key",
            key,
            f"policy key {key} exactly once (POL-R1), found {keys.count(key)}",
        )
        for key in contract.get("required_keys", [])
        if keys.count(key) != 1
    ]
    for r in table.rows:
        unit, whole = POLICY_UNITS[r["policy_key"]]
        if r["unit"] != unit:
            out.append(Anomaly(table.file, r["_line"], "unit", r["unit"], f"unit {unit} for {r['policy_key']}"))
        if whole and r["value"] != r["value"].to_integral_value():
            out.append(
                Anomaly(
                    table.file, r["_line"], "value", str(r["value"]), f"a whole number of {unit} for {r['policy_key']}"
                )
            )
    return out


def _foreign_keys(tables: dict[str, Table], contracts: dict[str, Contract]) -> list[Anomaly]:
    out: list[Anomaly] = []
    for name, contract in contracts.items():
        for fk in contract.get("foreign_keys", []):
            ref_table, ref_col = fk["references"].split(".")
            # a referenced row that is itself invalid is already reported: do not report it twice
            targets = {r[ref_col] for r in tables[ref_table].rows + tables[ref_table].rejected}
            out.extend(
                Anomaly(
                    contract["file"],
                    r["_line"],
                    fk["column"],
                    _text(r[fk["column"]]),
                    f"an existing {fk['references']}",
                )
                for r in tables[name].rows
                if not (r[fk["column"]] is None and fk.get("nullable")) and r[fk["column"]] not in targets
            )
    return out


def _fx_coverage(tables: dict[str, Table], as_of: date) -> list[Anomaly]:
    """FX-R1 and FX-R2: every rate the run needs must exist. Fail closed otherwise."""
    have = {(r["rate_date"], r["quote_currency"]) for r in tables["fx_rates"].rows}
    used = (
        {r["currency"] for r in tables["crm_deals"].rows}
        | {r["currency"] for r in tables["billing_invoices"].rows}
        | {r["currency"] for r in tables["bank_settlements"].rows}
        | {r["instructed_currency"] for r in tables["bank_settlements"].rows if r["instructed_currency"]}
    )
    needed: set[tuple[date, str, str]] = {(as_of, c, "FX-R1") for c in used if c != "EUR"}
    paid_ccy = {r["invoice_id"]: r["currency"] for r in tables["billing_invoices"].rows if r["status"] == "paid"}
    for r in tables["bank_settlements"].rows:
        if r["status"] != "settled" or r["settlement_date"] > as_of:  # later cash is out of the run
            continue
        effective = r["instructed_currency"] or r["currency"]
        pairs: set[str] = set()
        if r["instructed_currency"] and r["instructed_currency"] != r["currency"]:
            pairs |= {r["currency"], r["instructed_currency"]}  # R6
        target = paid_ccy.get(r["invoice_id"]) if r["invoice_id"] else None
        if target and target != effective:
            pairs |= {effective, target}  # R5: other-currency cash converted into the invoice currency
        needed |= {(r["settlement_date"], c, "FX-R2") for c in pairs if c != "EUR"}
    return [
        Anomaly("fx_rates.csv", None, "rate_date", day.isoformat(), f"a EUR/{ccy} rate on {day} ({rule})")
        for day, ccy, rule in sorted(needed)
        if (day, ccy) not in have
    ]


def load_dataset(
    data_dir: Path | str, as_of: date | None = None, contracts_dir: Path = CONTRACTS_DIR
) -> tuple[Dataset | None, list[Anomaly]]:
    data_dir = Path(data_dir)
    contracts = {n: load_contract(n, contracts_dir) for n in FILE_ORDER}
    tables: dict[str, Table] = {}
    anomalies: list[Anomaly] = []
    for name in FILE_ORDER:
        table, errs = validate_table(name, data_dir, contracts[name])
        tables[name] = table
        anomalies += errs
    file_errors = {a.file for a in anomalies}
    if contracts["revops_policy"]["file"] not in file_errors or tables["revops_policy"].rows:
        anomalies += _policy_checks(tables["revops_policy"], contracts["revops_policy"])
    anomalies += _foreign_keys(tables, contracts)
    if as_of is not None and not anomalies:
        anomalies += _fx_coverage(tables, as_of)
    anomalies.sort(
        key=lambda a: (FILE_ORDER.index(_name_of(a.file, contracts)), a.row or 0, a.column or "", a.expected)
    )
    if anomalies:
        return None, anomalies
    dataset = Dataset(
        tables["crm_deals"],
        tables["billing_invoices"],
        tables["bank_settlements"],
        tables["revops_policy"],
        tables["fx_rates"],
    )
    return dataset, []


def _name_of(fname: str, contracts: dict[str, Contract]) -> str:
    return next(n for n, c in contracts.items() if c["file"] == fname)
