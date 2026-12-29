"""Read a folder of tidy records. Fail closed: every anomaly is listed, never its value."""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from io import StringIO
from pathlib import Path
from typing import TypeVar, cast

from .billing import Amendment, Books, Credit, InvoiceLine, Obligation, Trigger
from .money import Money

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 250_000
COLUMNS = {
    "customers": ("customer_id", "name", "city", "parent_id"),
    "contracts": ("contract_id", "customer_id", "kind", "signed_on", "currency", "description"),
    "obligations": (
        "obligation_id",
        "contract_id",
        "trigger",
        "trigger_date",
        "proof",
        "amount_excl_tax",
        "currency",
        "invoice_by",
    ),
    "amendments": (
        "amendment_id",
        "obligation_id",
        "old_amount",
        "new_amount",
        "effective_on",
        "status",
        "approved_on",
    ),
    "invoices": ("invoice_id", "customer_id", "issued_on", "due_on", "currency", "status", "replaces"),
    "invoice_lines": ("line_id", "invoice_id", "obligation_id", "amount_excl_tax", "tax"),
    "credit_notes": ("credit_id", "line_id", "issued_on", "amount_excl_tax", "tax", "reason"),
}
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Anomaly:
    file: str
    line: int  # 0 when the whole file is concerned
    column: str
    expected: str


class RecordsRefusedError(ValueError):
    def __init__(self, anomalies: list[Anomaly]) -> None:
        self.anomalies = anomalies
        super().__init__(f"{len(anomalies)} anomalies")


@dataclass(frozen=True, slots=True)
class Records:
    books: Books
    customers: dict[str, str]  # identifier -> name


class _RefusedError(ValueError):
    def __init__(self, column: str, expected: str) -> None:
        self.column, self.expected = column, expected
        super().__init__(expected)


class _FollowsError(ValueError):
    """This row points at a record already refused: one mistake gives one message."""


class _Table(dict[str, T]):
    """The rows accepted from one file, and the identifiers it refused (None: the whole file)."""

    def __init__(self) -> None:
        super().__init__()
        self.refused: set[str] | None = set()


class _Row:
    """One line of a file. Each getter refuses rather than guesses."""

    def __init__(self, line: int, cells: dict[str, str]) -> None:
        self.line, self.cells = line, cells

    def text(self, column: str) -> str:
        value = self.cells[column]
        if len(value) > 240 or (value and not value.isprintable()):
            raise _RefusedError(column, "at most 240 printable characters")
        return value

    def key(self, column: str) -> str:
        if _IDENTIFIER.fullmatch(self.cells[column]) is None:
            raise _RefusedError(column, "an identifier: letters, digits, - and _")
        return self.cells[column]

    def ref(self, column: str, table: _Table[T]) -> T:
        found = table.get(self.key(column))
        if found is None and (table.refused is None or self.cells[column] in table.refused):
            raise _FollowsError
        if found is None:
            raise _RefusedError(column, "an identifier that exists")
        return found

    def day(self, column: str) -> date:
        try:
            if _DAY.fullmatch(self.cells[column]):
                return date.fromisoformat(self.cells[column])
        except ValueError:
            pass
        raise _RefusedError(column, "a date, YYYY-MM-DD")

    def one_of(self, column: str, allowed: tuple[str, ...]) -> str:
        if self.cells[column] not in allowed:
            raise _RefusedError(column, "one of " + ", ".join(allowed))
        return self.cells[column]

    def money(self, column: str, currency: str) -> Money:
        try:
            return Money.from_text(self.cells[column], currency)
        except ValueError as exc:
            raise _RefusedError(column, "an amount at the precision of a supported currency") from exc


def _content(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise _RefusedError("", "a regular file")
    if path.stat().st_size > MAX_BYTES:
        raise _RefusedError("", "at most 50 MB")
    return path.read_text(encoding="utf-8-sig")


def _open(folder: Path, name: str, anomalies: list[Anomaly]) -> list[_Row] | None:
    rows: list[_Row] = []
    line = 0
    try:
        lines = csv.reader(StringIO(_content(folder / f"{name}.csv"), newline=""), strict=True)
        header = next(lines, [])
        line = 1
        if sorted(header) != sorted(COLUMNS[name]):
            raise _RefusedError("", "exactly the columns " + ", ".join(COLUMNS[name]))
        for cells in lines:
            line = lines.line_num
            if len(rows) == MAX_ROWS:
                raise _RefusedError("", "at most 250,000 rows")
            if len(cells) != len(header):
                raise _RefusedError("", f"{len(header)} cells")
            rows.append(_Row(line, dict(zip(header, cells, strict=True))))
    except _RefusedError as exc:
        anomalies.append(Anomaly(f"{name}.csv", line, "", exc.expected))
        return None
    except (UnicodeDecodeError, csv.Error):
        anomalies.append(Anomaly(f"{name}.csv", 0, "", "a valid UTF-8 comma-separated file"))
        return None
    return rows


def load(folder: Path) -> Records:
    """Read the seven files, or raise RecordsRefusedError with every anomaly found."""
    anomalies: list[Anomaly] = []

    def table(name: str, build: Callable[[_Row], T]) -> _Table[T]:
        found: _Table[T] = _Table()
        rows = _open(folder, name, anomalies)
        if rows is None:
            found.refused = None
            return found
        refused = found.refused = set()
        for row in rows:
            try:
                key = row.key(COLUMNS[name][0])
                if key in found:
                    raise _RefusedError(COLUMNS[name][0], "an identifier used once")
                found[key] = build(row)
                continue
            except _FollowsError:
                pass
            except _RefusedError as exc:
                anomalies.append(Anomaly(f"{name}.csv", row.line, exc.column, exc.expected))
            except ValueError as exc:
                anomalies.append(Anomaly(f"{name}.csv", row.line, "", str(exc)))
            refused.add(row.cells[COLUMNS[name][0]])
        return found

    customers = table("customers", lambda r: r.text("name"))
    contracts = table("contracts", lambda r: (_known(r, "customer_id", customers), r.text("currency")))

    def obligation(r: _Row) -> Obligation:
        customer, currency = r.ref("contract_id", contracts)
        return Obligation(
            key=r.key("obligation_id"),
            customer_id=customer,
            trigger=cast(Trigger, r.one_of("trigger", ("schedule", "delivery", "milestone"))),
            trigger_date=r.day("trigger_date"),
            proof=r.text("proof").strip(),
            price=r.money("amount_excl_tax", r.one_of("currency", (currency,))),
            invoice_by=r.day("invoice_by"),
        )

    obligations = table("obligations", obligation)

    def amendment(r: _Row) -> Amendment:
        due = r.ref("obligation_id", obligations)
        approved = r.one_of("status", ("approved", "pending")) == "approved"
        if not approved and r.text("approved_on"):
            raise _RefusedError("approved_on", "nothing while the amendment is pending")
        return Amendment(
            key=r.key("amendment_id"),
            obligation_id=due.key,
            old=r.money("old_amount", due.price.currency),
            new=r.money("new_amount", due.price.currency),
            effective_on=r.day("effective_on"),
            approved_on=r.day("approved_on") if approved else None,
        )

    amendments = table("amendments", amendment)
    invoices = table(
        "invoices",
        lambda r: (
            _known(r, "customer_id", customers),
            r.text("currency"),
            r.day("issued_on"),
            r.one_of("status", ("issued", "void")) == "void",
        ),
    )

    def line(r: _Row) -> InvoiceLine:
        customer, currency, issued_on, void = r.ref("invoice_id", invoices)
        return InvoiceLine(
            key=r.key("line_id"),
            invoice_id=r.key("invoice_id"),
            customer_id=customer,
            obligation_id=r.ref("obligation_id", obligations).key,
            net=r.money("amount_excl_tax", currency),
            tax=r.money("tax", currency),
            issued_on=issued_on,
            void=void,
        )

    lines = table("invoice_lines", line)

    def credit(r: _Row) -> Credit:
        origin = r.ref("line_id", lines)
        return Credit(
            key=r.key("credit_id"),
            line_id=origin.key,
            net=r.money("amount_excl_tax", origin.net.currency),
            tax=r.money("tax", origin.net.currency),
            issued_on=r.day("issued_on"),
        )

    credits = table("credit_notes", credit)
    if anomalies:
        raise RecordsRefusedError(anomalies)
    books = Books(
        obligations=tuple(obligations.values()),
        amendments=tuple(amendments.values()),
        lines=tuple(lines.values()),
        credits=tuple(credits.values()),
    )
    return Records(books, customers)


def _known(row: _Row, column: str, table: _Table[str]) -> str:
    row.ref(column, table)
    return row.key(column)
