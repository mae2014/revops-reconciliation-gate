"""Read a folder of tidy records. Fail closed: every anomaly is listed, never its value."""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from io import StringIO
from pathlib import Path
from typing import TypeVar, cast

from .billing import Amendment, Books, Credit, InvoiceLine, Obligation, Trigger
from .cash import Allocation, CashBooks, Certificate, Invoice, Payment, Status
from .money import SUPPORTED_CURRENCIES, Money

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
    "payments": (
        "payment_id",
        "customer_id",
        "paid_on",
        "gross_amount",
        "fee",
        "currency",
        "channel",
        "status",
        "reference",
        "withholding_claimed",
    ),
    "allocations": ("allocation_id", "payment_id", "invoice_id", "amount"),
    "withholdings": ("certificate_id", "invoice_id", "amount", "received_on"),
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
    cash: CashBooks
    customers: dict[str, str]  # identifier -> name
    remarks: dict[str, str] = field(default_factory=dict)  # payment -> a sentence more precise than its reason
    suspended: frozenset[str] = frozenset()  # customers nobody may remind until a line is corrected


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


class _Folder:
    """The files of one folder, and everything wrong found in them so far."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.anomalies: list[Anomaly] = []

    def table(self, name: str, build: Callable[[_Row], T]) -> _Table[T]:
        found: _Table[T] = _Table()
        rows = _open(self.path, name, self.anomalies)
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
                self.anomalies.append(Anomaly(f"{name}.csv", row.line, exc.column, exc.expected))
            except ValueError as exc:
                self.anomalies.append(Anomaly(f"{name}.csv", row.line, "", str(exc)))
            refused.add(row.cells[COLUMNS[name][0]])
        return found


Contracts = _Table[tuple[str, str]]  # contract -> customer, currency


def _billing(folder: _Folder, contracts: Contracts, invoices: _Table[Invoice]) -> Books:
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

    obligations = folder.table("obligations", obligation)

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

    amendments = folder.table("amendments", amendment)

    def line(r: _Row) -> InvoiceLine:
        invoice = r.ref("invoice_id", invoices)
        return InvoiceLine(
            key=r.key("line_id"),
            invoice_id=invoice.key,
            customer_id=invoice.customer_id,
            obligation_id=r.ref("obligation_id", obligations).key,
            net=r.money("amount_excl_tax", invoice.currency),
            tax=r.money("tax", invoice.currency),
            issued_on=invoice.issued_on,
            void=invoice.void,
        )

    lines = folder.table("invoice_lines", line)

    def credit(r: _Row) -> Credit:
        origin = r.ref("line_id", lines)
        return Credit(
            key=r.key("credit_id"),
            line_id=origin.key,
            net=r.money("amount_excl_tax", origin.net.currency),
            tax=r.money("tax", origin.net.currency),
            issued_on=r.day("issued_on"),
        )

    credits = folder.table("credit_notes", credit)
    billed = {row.invoice_id for row in lines.values()}
    if lines.refused == set() and any(not i.void and i.key not in billed for i in invoices.values()):
        folder.anomalies.append(Anomaly("invoice_lines.csv", 0, "invoice_id", "a line for every issued invoice"))

    return Books(
        obligations=tuple(obligations.values()),
        amendments=tuple(amendments.values()),
        lines=tuple(lines.values()),
        credits=tuple(credits.values()),
    )


def _cash(folder: _Folder, customers: _Table[str], invoices: _Table[Invoice]) -> CashBooks:
    def payment(r: _Row) -> Payment:
        currency = r.one_of("currency", SUPPORTED_CURRENCIES)
        return Payment(
            key=r.key("payment_id"),
            customer_id=_known(r, "customer_id", customers),
            paid_on=r.day("paid_on"),
            gross=r.money("gross_amount", currency),
            fee=r.money("fee", currency),
            status=cast(Status, r.one_of("status", ("settled", "pending", "reversed"))),
            withheld=r.money("withholding_claimed", currency),
        )

    payments = folder.table("payments", payment)

    def allocation(r: _Row) -> Allocation:
        origin = r.ref("payment_id", payments)
        return Allocation(
            key=r.key("allocation_id"),
            payment_id=origin.key,
            invoice_id=r.ref("invoice_id", invoices).key,
            amount=r.money("amount", origin.gross.currency),
        )

    allocations = folder.table("allocations", allocation)

    def certificate(r: _Row) -> Certificate:
        invoice = r.ref("invoice_id", invoices)
        return Certificate(
            key=r.key("certificate_id"),
            invoice_id=invoice.key,
            amount=r.money("amount", invoice.currency),
            received_on=r.day("received_on"),
        )

    certificates = folder.table("withholdings", certificate)
    return CashBooks(
        invoices=tuple(invoices.values()),
        payments=tuple(payments.values()),
        allocations=tuple(allocations.values()),
        certificates=tuple(certificates.values()),
    )


def load(path: Path) -> Records:
    """Read the ten files, or raise RecordsRefusedError with every anomaly found."""
    folder = _Folder(path)
    customers = folder.table("customers", lambda r: r.text("name"))
    contracts = folder.table("contracts", lambda r: (_known(r, "customer_id", customers), r.text("currency")))
    invoices = folder.table(
        "invoices",
        lambda r: Invoice(
            key=r.key("invoice_id"),
            customer_id=_known(r, "customer_id", customers),
            issued_on=r.day("issued_on"),
            due_on=r.day("due_on"),
            currency=r.one_of("currency", SUPPORTED_CURRENCIES),
            void=r.one_of("status", ("issued", "void")) == "void",
        ),
    )

    books = _billing(folder, contracts, invoices)
    cash = _cash(folder, customers, invoices)
    if folder.anomalies:
        raise RecordsRefusedError(folder.anomalies)
    return Records(books, cash, customers)


def _known(row: _Row, column: str, table: _Table[str]) -> str:
    row.ref(column, table)
    return row.key(column)
