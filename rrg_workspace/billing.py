"""Was each amount a contract allows invoiced, once and at the agreed price? See specs/workspace/v0.2."""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol, TypeVar

from .money import Money

Trigger = Literal["schedule", "delivery", "milestone"]
Kind = Literal["not_triggered", "matched", "open", "to_review", "underbilled", "to_justify", "overbilled"]
FINDINGS: tuple[Kind, ...] = ("underbilled", "to_justify", "overbilled", "to_review")


@dataclass(frozen=True, slots=True)
class Obligation:
    key: str
    customer_id: str
    trigger: Trigger
    trigger_date: date
    proof: str
    price: Money
    invoice_by: date

    def __post_init__(self) -> None:
        if self.price.amount <= 0:
            raise ValueError("an obligation needs a positive price")


@dataclass(frozen=True, slots=True)
class Amendment:
    key: str
    obligation_id: str
    old: Money
    new: Money
    effective_on: date
    approved_on: date | None  # None while it waits for approval

    def __post_init__(self) -> None:
        if self.old.currency != self.new.currency or self.new.amount < 0:
            raise ValueError("an amendment keeps its currency and never goes below zero")


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    key: str
    invoice_id: str
    customer_id: str
    obligation_id: str
    net: Money
    tax: Money
    issued_on: date
    void: bool

    def __post_init__(self) -> None:
        _check_taxed(self.net, self.tax)


@dataclass(frozen=True, slots=True)
class Credit:
    key: str
    line_id: str
    net: Money
    tax: Money
    issued_on: date

    def __post_init__(self) -> None:
        _check_taxed(self.net, self.tax)


@dataclass(frozen=True, slots=True)
class Finding:
    """What one obligation shows. `amount` is None when nothing can be priced yet."""

    obligation_id: str
    kind: Kind
    amount: Money | None
    reason: str


@dataclass(frozen=True, slots=True)
class Decision:
    obligation_id: str
    price: Money
    net_billed: Money
    findings: tuple[Finding, ...]
    sources: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Books:
    obligations: tuple[Obligation, ...]
    amendments: tuple[Amendment, ...] = ()
    lines: tuple[InvoiceLine, ...] = ()
    credits: tuple[Credit, ...] = ()


class _Keyed(Protocol):
    @property
    def key(self) -> str: ...


R = TypeVar("R", bound=_Keyed)
S = TypeVar("S")
G = TypeVar("G", bound=Hashable)


def _check_taxed(net: Money, tax: Money) -> None:
    if net.currency != tax.currency or net.amount <= 0 or tax.amount < 0:
        raise ValueError("a positive amount and its tax, in one currency, are required")


def _index(rows: Iterable[R]) -> dict[str, R]:
    found: dict[str, R] = {}
    for row in rows:
        if found.setdefault(row.key, row) is not row:
            raise ValueError("duplicate identifier")
    return found


def _group(rows: Iterable[S], keys: Iterable[G], known: Iterable[G]) -> dict[G, list[S]]:
    groups: dict[G, list[S]] = {key: [] for key in known}
    for row, key in zip(rows, keys, strict=True):
        if key not in groups:
            raise ValueError("unknown reference")
        groups[key].append(row)
    return groups


def _zero(currency: str) -> Money:
    return Money.from_text("0", currency)


def _sum(amounts: Iterable[Money], currency: str) -> Money:
    total = _zero(currency)
    for amount in amounts:
        total = total.add(amount)
    return total


def _least(a: Money, b: Money) -> Money:
    return a if a.subtract(b).amount <= 0 else b


@dataclass(frozen=True, slots=True)
class _File:
    """Everything known at the cutoff about one obligation."""

    due: Obligation
    approved: Sequence[Amendment]
    pending: Sequence[Amendment]
    lines: Sequence[InvoiceLine]
    credits: Mapping[str, Sequence[Credit]]

    def all_credits(self) -> list[Credit]:
        return [credit for line in self.lines for credit in self.credits[line.key]]

    def currencies(self) -> set[str]:
        amounts = [line.net for line in self.lines] + [credit.net for credit in self.all_credits()]
        return {m.currency for m in [*amounts, *(a.new for a in (*self.approved, *self.pending))]}

    def agreed_price(self) -> Money | None:
        """The price in force, or None when an approved amendment starts from another price."""
        price = self.due.price
        for change in self.approved:
            if change.old != price:
                return None
            price = change.new
        return price

    def credit_above_line(self) -> bool:
        for line in self.lines:
            rows, currency = self.credits[line.key], line.net.currency
            net, tax = _sum((c.net for c in rows), currency), _sum((c.tax for c in rows), currency)
            if net.amount > line.net.amount or tax.amount > line.tax.amount:
                return True
        return False

    def doubt(self, cutoff: date) -> str | None:
        if self.due.trigger_date > cutoff:
            return "invoiced_before_trigger"
        if self.due.trigger != "schedule" and not self.due.proof:
            return "missing_proof"
        if self.currencies() - {self.due.price.currency}:
            return "currency_conflict"
        if any(line.customer_id != self.due.customer_id for line in self.lines):
            return "customer_conflict"
        if self.agreed_price() is None:
            return "amendment_conflict"
        return "credit_above_line" if self.credit_above_line() else None

    def repeated(self) -> bool:
        return any(
            a.net == b.net and a.invoice_id != b.invoice_id
            for i, a in enumerate(self.lines)
            for b in self.lines[i + 1 :]
        )

    def explained(self, price: Money, gap: Money) -> tuple[Money, str]:
        """The part of a shortfall that a document explains without settling it."""
        credited = _sum((c.net for c in self.all_credits()), price.currency)
        proposed = _zero(price.currency)
        for change in self.pending:
            cut = price.subtract(change.new)
            proposed = cut if cut.amount > proposed.amount else proposed
        if proposed.amount >= credited.amount:
            return _least(proposed, gap), "reduction_not_approved"
        return _least(credited, gap), "credit_without_amendment"


def _findings(
    file: _File, price: Money, billed: Money, cutoff: date, tolerance: Money
) -> list[tuple[Kind, Money, str]]:
    gap = price.subtract(billed)
    if abs(gap.amount) <= tolerance.amount:
        return [("matched", _zero(price.currency), "")]
    if gap.amount < 0:
        reason = "repeated_amount" if file.repeated() else "above_price"
        return [("overbilled", billed.subtract(price), reason)]
    if cutoff <= file.due.invoice_by:
        return [("open", gap, "still_in_time")]
    explained, why = file.explained(price, gap)
    rest = gap.subtract(explained)
    parts: list[tuple[Kind, Money, str]] = [
        ("underbilled", rest, "short_invoice" if file.lines else "never_invoiced"),
        ("to_justify", explained, why),
    ]
    return [part for part in parts if part[1].amount > 0]


def _decide(file: _File, cutoff: date, tolerance: Money) -> Decision:
    due = file.due
    used = [due.key, *(a.key for a in (*file.approved, *file.pending)), *(line.key for line in file.lines)]
    sources = (*used, *(credit.key for credit in file.all_credits()))
    nothing = _zero(due.price.currency)
    if due.trigger_date > cutoff and not file.lines:
        return Decision(due.key, due.price, nothing, (Finding(due.key, "not_triggered", None, ""),), sources)
    doubt = file.doubt(cutoff)
    price = file.agreed_price()
    if doubt is not None or price is None:
        # Nothing is subtracted in doubt: the amounts may not even be in the same currency.
        return Decision(due.key, due.price, nothing, (Finding(due.key, "to_review", None, doubt or ""),), sources)
    lines = _sum((line.net for line in file.lines), price.currency)
    billed = lines.subtract(_sum((c.net for c in file.all_credits()), price.currency))
    found = _findings(file, price, billed, cutoff, tolerance)
    return Decision(due.key, price, billed, tuple(Finding(due.key, *part) for part in found), sources)


def review(books: Books, cutoff: date, tolerances: Mapping[str, Money]) -> tuple[Decision, ...]:
    """One decision per obligation, as the records stood at the end of the cutoff date."""
    dues, lines = _index(books.obligations), _index(books.lines)
    _index(books.amendments)
    _index(books.credits)
    changes = _group(books.amendments, (a.obligation_id for a in books.amendments), dues)
    billed = _group(books.lines, (line.obligation_id for line in books.lines), dues)
    credited = _group(books.credits, (c.line_id for c in books.credits), lines)
    decisions = []
    for key in sorted(dues):
        due = dues[key]
        limit = tolerances.get(due.price.currency)
        if limit is None or limit.currency != due.price.currency or limit.amount < 0:
            raise ValueError("a tolerance is required for each currency")
        known = sorted(
            (a for a in changes[key] if a.effective_on <= cutoff),
            key=lambda a: (a.effective_on, a.approved_on or date.max, a.key),
        )
        live = sorted((x for x in billed[key] if not x.void and x.issued_on <= cutoff), key=lambda x: x.key)
        file = _File(
            due=due,
            approved=[a for a in known if a.approved_on and a.approved_on <= cutoff],
            pending=[a for a in known if a.approved_on is None],
            lines=live,
            credits={
                line.key: sorted((c for c in credited[line.key] if c.issued_on <= cutoff), key=lambda c: c.key)
                for line in live
            },
        )
        decisions.append(_decide(file, cutoff, limit))
    return tuple(decisions)
