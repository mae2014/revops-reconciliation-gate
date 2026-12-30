"""Who still owes money, who may be reminded, which money is not matched. See specs/workspace/v0.2/cash-review.md."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from .billing import Books, Credit, Decision, InvoiceLine
from .common import group, index, tolerance, total
from .money import Money

Status = Literal["settled", "pending", "reversed"]
InvoiceKind = Literal["settled", "credit_balance", "not_due", "hold", "remind"]


@dataclass(frozen=True, slots=True)
class Invoice:
    key: str
    customer_id: str
    issued_on: date
    due_on: date
    currency: str
    void: bool


@dataclass(frozen=True, slots=True)
class Payment:
    key: str
    customer_id: str
    paid_on: date
    gross: Money
    fee: Money
    status: Status
    withheld: Money

    def __post_init__(self) -> None:
        if len({self.gross.currency, self.fee.currency, self.withheld.currency}) != 1:
            raise ValueError("a payment has one currency")
        if self.gross.amount <= 0 or self.withheld.amount < 0 or not 0 <= self.fee.amount <= self.gross.amount:
            raise ValueError("a positive payment, and a fee within it, are required")


@dataclass(frozen=True, slots=True)
class Allocation:
    key: str
    payment_id: str
    invoice_id: str
    amount: Money

    def __post_init__(self) -> None:
        if self.amount.amount <= 0:
            raise ValueError("an allocation is positive")


@dataclass(frozen=True, slots=True)
class Certificate:
    key: str
    invoice_id: str
    amount: Money
    received_on: date

    def __post_init__(self) -> None:
        if self.amount.amount <= 0:
            raise ValueError("a certificate is positive")


@dataclass(frozen=True, slots=True)
class CashBooks:
    invoices: tuple[Invoice, ...]
    payments: tuple[Payment, ...] = ()
    allocations: tuple[Allocation, ...] = ()
    certificates: tuple[Certificate, ...] = ()


@dataclass(frozen=True, slots=True)
class InvoiceDecision:
    invoice_id: str
    kind: InvoiceKind
    reason: str
    total: Money
    cash: Money
    certified: Money
    remaining: Money  # negative when the customer has a credit


@dataclass(frozen=True, slots=True)
class PaymentDecision:
    payment_id: str
    matched: bool
    reason: str
    left: Money


@dataclass(frozen=True, slots=True)
class CashReview:
    invoices: tuple[InvoiceDecision, ...]
    payments: tuple[PaymentDecision, ...]


def disputed(decisions: Collection[Decision]) -> frozenset[str]:
    """The obligations whose invoices nobody should chase before the invoice itself is corrected."""
    return frozenset(d.obligation_id for d in decisions for f in d.findings if f.kind in ("overbilled", "to_review"))


# The first reason that applies wins, in the order of the specification.
_HOLD = (
    "billing_disputed",
    "paid_by_other_company",
    "payment_pending",
    "payment_to_correct",
    "certificate_missing",
    "unmatched_cash",
    "line_set_aside",
)
_UNMATCHED = (
    "above_payment",
    "other_company",
    "other_currency",
    "invoice_not_valid",
    "above_invoice",
    "no_invoice",
    "remainder",
)
_ON_INVOICE = {
    "above_payment": "payment_to_correct",
    "other_company": "paid_by_other_company",
    "other_currency": "payment_to_correct",
    "above_invoice": "payment_to_correct",
}


@dataclass(slots=True)
class _Desk:
    """What is known at the cutoff. Built once, in the order the rules need."""

    invoices: Mapping[str, Invoice]  # valid ones only
    billed: Mapping[str, Money]  # with tax, before credits
    payments: Mapping[str, Payment]
    confirmed: list[Allocation] = field(default_factory=list)
    refused: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # payment -> reasons
    holds: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # invoice -> reasons
    returned: set[str] = field(default_factory=set)

    def refuse(self, row: Allocation, reason: str) -> None:
        self.refused[row.payment_id].add(reason)
        if reason in _ON_INVOICE:
            self.holds[row.invoice_id].add(_ON_INVOICE[reason])

    def problem(self, row: Allocation) -> str | None:
        payment, invoice = self.payments[row.payment_id], self.invoices.get(row.invoice_id)
        if invoice is None:
            return "invoice_not_valid"
        if payment.customer_id != invoice.customer_id:
            return "other_company"
        return "other_currency" if payment.gross.currency != invoice.currency else None

    def read(self, by_payment: Mapping[str, list[Allocation]]) -> None:
        for key, rows in by_payment.items():
            payment = self.payments[key]
            if payment.status != "settled":
                for row in rows:
                    if payment.status == "pending":
                        self.holds[row.invoice_id].add("payment_pending")
                    else:
                        self.returned.add(row.invoice_id)
                continue
            above = total((r.amount for r in rows), payment.gross.currency).amount > payment.gross.amount
            for row in rows:
                problem = "above_payment" if above else self.problem(row)
                if problem is None:
                    self.confirmed.append(row)
                else:
                    self.refuse(row, problem)
        self._cap_invoices()

    def _cap_invoices(self) -> None:
        kept: list[Allocation] = []
        for key, rows in group(self.confirmed, (r.invoice_id for r in self.confirmed), self.invoices).items():
            if total((r.amount for r in rows), self.invoices[key].currency).amount <= self.billed[key].amount:
                kept += rows
                continue
            for row in rows:
                self.refuse(row, "above_invoice")
        self.confirmed = kept


def _check_allocations(books: CashBooks, payments: Mapping[str, Payment]) -> None:
    for row in books.allocations:
        payment = payments.get(row.payment_id)
        if payment is None:
            raise ValueError("unknown reference")
        if row.amount.currency != payment.gross.currency:
            raise ValueError("an allocation is in the currency of its payment")


def _payments(desk: _Desk, limits: Mapping[str, Money]) -> tuple[PaymentDecision, ...]:
    used = group(desk.confirmed, (r.payment_id for r in desk.confirmed), desk.payments)
    out = []
    for key in sorted(desk.payments):
        payment = desk.payments[key]
        if payment.status != "settled":
            continue
        currency = payment.gross.currency
        left = payment.gross.subtract(total((r.amount for r in used[key]), currency))
        if left.amount <= tolerance(limits, currency).amount:
            out.append(PaymentDecision(key, matched=True, reason="", left=left))
            continue
        reasons = desk.refused[key] | {"remainder" if used[key] else "no_invoice"}
        out.append(PaymentDecision(key, matched=False, reason=min(reasons, key=_UNMATCHED.index), left=left))
    return tuple(out)


def _missing_certificates(desk: _Desk, certified: Mapping[str, Money]) -> None:
    """Hold every invoice of a payment that claimed more withholding than its invoices are certified for."""
    for key, rows in group(desk.confirmed, (r.payment_id for r in desk.confirmed), desk.payments).items():
        payment = desk.payments[key]
        invoices = sorted({r.invoice_id for r in rows})
        if payment.withheld.amount > total((certified[i] for i in invoices), payment.gross.currency).amount:
            for invoice in invoices:
                desk.holds[invoice].add("certificate_missing")


def _amounts(
    invoice: Invoice, lines: list[InvoiceLine], credits: Mapping[str, list[Credit]], cutoff: date
) -> tuple[Money, Money]:
    """What was invoiced with tax, before and after the credit notes known at the cutoff."""
    before = total((part for line in lines for part in (line.net, line.tax)), invoice.currency)
    known = [c for line in lines for c in credits[line.key] if c.issued_on <= cutoff]
    return before, before.subtract(total((part for c in known for part in (c.net, c.tax)), invoice.currency))


def _invoice(
    invoice: Invoice,
    amounts: tuple[Money, Money, Money],
    *,
    reasons: set[str],
    returned: bool,
    cutoff: date,
    limit: Money,
) -> InvoiceDecision:
    owed, cash, certified = amounts
    remaining = owed.subtract(cash).subtract(certified)
    kind: InvoiceKind
    reason = ""
    if abs(remaining.amount) <= limit.amount:
        kind = "settled"
    elif remaining.amount < 0:
        kind = "credit_balance"
    elif invoice.due_on >= cutoff:
        kind = "not_due"
    elif reasons:
        kind, reason = "hold", min(reasons, key=_HOLD.index)
    else:
        partly = cash.amount > 0 or certified.amount > 0
        kind, reason = "remind", "payment_returned" if returned else ("partly_paid" if partly else "unpaid")
    return InvoiceDecision(invoice.key, kind, reason, owed, cash, certified, remaining)


def review_cash(
    cash: CashBooks,
    books: Books,
    billing: Collection[Decision],
    cutoff: date,
    tolerances: Mapping[str, Money],
    *,
    suspended: Collection[str] = (),
) -> CashReview:
    """Read invoices and payments as they stood at the end of the cutoff date.

    `suspended`: customers nobody may remind, because a payment that may be theirs could not be read.
    """
    every, payments = index(cash.invoices), index(cash.payments)
    index(cash.allocations)
    index(cash.certificates)
    _check_allocations(cash, payments)
    lines = group(books.lines, (line.invoice_id for line in books.lines), every)
    credits = group(books.credits, (c.line_id for c in books.credits), index(books.lines))
    by_payment = group(cash.allocations, (r.payment_id for r in cash.allocations), payments)
    group(cash.allocations, (r.invoice_id for r in cash.allocations), every)  # every invoice named must exist
    papers = group(cash.certificates, (c.invoice_id for c in cash.certificates), every)

    valid = {k: v for k, v in sorted(every.items()) if not v.void and v.issued_on <= cutoff}
    if any(not lines[key] for key in valid):
        raise ValueError("an issued invoice needs at least one line")
    sums = {key: _amounts(invoice, lines[key], credits, cutoff) for key, invoice in valid.items()}
    known = {k: v for k, v in payments.items() if v.paid_on <= cutoff}
    desk = _Desk(valid, {key: before for key, (before, _) in sums.items()}, known)
    desk.read({key: rows for key, rows in by_payment.items() if key in known})

    certified = {
        key: total((c.amount for c in papers[key] if c.received_on <= cutoff), invoice.currency)
        for key, invoice in valid.items()
    }
    _missing_certificates(desk, certified)
    contested = disputed(billing)
    paid = _payments(desk, tolerances)
    waiting = {payments[p.payment_id].customer_id for p in paid if not p.matched}
    # Money on its way that names no invoice may settle any of this customer's invoices.
    coming = {p.customer_id for k, p in known.items() if p.status == "pending" and not by_payment[k]}
    received = group(desk.confirmed, (r.invoice_id for r in desk.confirmed), valid)
    out = []
    for key, invoice in valid.items():
        reasons = set(desk.holds[key])
        if any(line.obligation_id in contested for line in lines[key]):
            reasons.add("billing_disputed")
        if invoice.customer_id in waiting:
            reasons.add("unmatched_cash")
        if invoice.customer_id in coming:
            reasons.add("payment_pending")
        if invoice.customer_id in suspended:
            reasons.add("line_set_aside")
        money = (sums[key][1], total((r.amount for r in received[key]), invoice.currency), certified[key])
        limit = tolerance(tolerances, invoice.currency)
        out.append(_invoice(invoice, money, reasons=reasons, returned=key in desk.returned, cutoff=cutoff, limit=limit))
    return CashReview(tuple(out), paid)
