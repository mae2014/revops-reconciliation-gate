"""The two reviews as causes: what to do, for which amounts, and where each figure comes from."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from onboarding.ledgers import Ledgers
from rrg_workspace.__main__ import INVOICE_REASONS, INVOICES, PAYMENT_REASONS, REASONS, TITLES, shown
from rrg_workspace.billing import FINDINGS, Decision, review
from rrg_workspace.cash import CashReview, review_cash
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money
from rrg_workspace.records import Records

MAX_SENT = 2000
LOOSE = "loose"
FAMILIES: dict[str, str] = {
    **{str(kind): title for kind, title in TITLES.items()},
    **{str(kind): title for kind, title in INVOICES.items()},
    LOOSE: "Argent reçu, à rattacher",
}
TONES = {"underbilled": "High", "overbilled": "High", "remind": "High"}


@dataclass(frozen=True, slots=True)
class Entry:
    family: str
    reason: str
    key: str  # the same from one reading to the next
    title: str
    customer: str
    amount: Money | None
    facts: tuple[tuple[str, str], ...]
    sources: tuple[tuple[str, str], ...]  # what it is, where it is
    remark: str = ""

    @property
    def identity(self) -> tuple[str, str, str]:
        return self.family, self.reason, self.key


@dataclass(slots=True)
class Result:
    ledgers: Ledgers
    cutoff: date
    entries: list[Entry] = field(default_factory=list)
    checked: dict[str, int] = field(default_factory=dict)


def _day(day: date) -> str:
    return f"{day:%d/%m/%Y}"


def examine(ledgers: Ledgers, cutoff: date) -> Result:
    """Runs the two reviews as they are, and only arranges what they say."""
    found = Result(ledgers, cutoff)
    records = ledgers.records
    if records is None:
        return found
    zero = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
    decisions = review(records.books, cutoff, zero)
    cash = review_cash(records.cash, records.books, decisions, cutoff, zero, suspended=records.suspended)
    found.entries = [
        *_billing(records, decisions, ledgers.sources),
        *_invoices(records, cash, ledgers.sources, cutoff),
        *_payments(records, cash),
    ]
    found.checked = {"facturation": len(decisions), "paiements": len(cash.invoices)}
    return found


def _billing(records: Records, decisions: Iterable[Decision], places: Mapping[str, str]) -> Iterable[Entry]:
    dues = {due.key: due for due in records.books.obligations}
    for decision in decisions:
        due = dues[decision.obligation_id]
        for finding in decision.findings:
            if finding.kind not in FINDINGS:
                continue
            facts = [("Prix convenu, hors taxes", shown(decision.price))]
            if finding.amount:
                facts.append(("Déjà facturé, hors taxes", shown(decision.net_billed)))
            facts += [("Date prévue au contrat", _day(due.trigger_date)), ("À facturer avant le", _day(due.invoice_by))]
            # An amendment is a note on the line of the contract.
            sources = [(key, places.get(key, places[due.key])) for key in decision.sources]
            yield Entry(
                finding.kind,
                finding.reason,
                due.key,
                due.key,
                records.customers[due.customer_id],
                finding.amount,
                tuple(facts),
                tuple(sources),
            )


def _invoices(records: Records, cash: CashReview, places: Mapping[str, str], cutoff: date) -> Iterable[Entry]:
    invoices = {invoice.key: invoice for invoice in records.cash.invoices}
    parts: dict[str, list[tuple[str, str]]] = defaultdict(list)
    bills = {line.key: line.invoice_id for line in records.books.lines}
    for line in records.books.lines:
        parts[line.invoice_id].append((line.key, places[line.key]))
    for credit in records.books.credits:
        parts[bills[credit.line_id]].append((f"Avoir {credit.key}", places[credit.key]))
    for share in records.cash.allocations:
        parts[share.invoice_id].append((f"Paiement affecté, {shown(share.amount)}", share.payment_id))
    for found in cash.invoices:
        if found.kind not in INVOICES:
            continue
        invoice, left = invoices[found.invoice_id], found.remaining
        late = (cutoff - invoice.due_on).days
        facts = [
            ("Montant de la facture, taxes comprises", shown(found.total)),
            ("Reçu et rattaché", shown(found.cash)),
            ("Échéance", _day(invoice.due_on) + (f", {late} jour(s) de retard" if late > 0 else "")),
        ]
        if found.certified.amount:
            facts.insert(2, ("Retenue, attestation reçue", shown(found.certified)))
        yield Entry(
            found.kind,
            found.reason,
            invoice.key,
            invoice.key,
            records.customers[invoice.customer_id],
            left if left.amount > 0 else left.negated(),
            tuple(facts),
            tuple(parts[invoice.key]),
        )


def _payments(records: Records, cash: CashReview) -> Iterable[Entry]:
    payments = {payment.key: payment for payment in records.cash.payments}
    for found in cash.payments:
        if found.matched:
            continue
        payment = payments[found.payment_id]
        facts = [("Somme envoyée par le client", shown(payment.gross)), ("À rattacher", shown(found.left))]
        if payment.fee.amount:
            facts.append(("Dont frais gardés par l'opérateur", shown(payment.fee)))
        yield Entry(
            LOOSE,
            found.reason,
            payment.key,
            f"Paiement du {_day(payment.paid_on)}",
            records.customers[payment.customer_id],
            found.left,
            tuple(facts),
            (("Paiement", payment.key),),
            records.remarks.get(payment.key, ""),
        )


# ---- Causes --------------------------------------------------------------------------------------------


def _sentence(family: str, reason: str) -> str:
    if family == LOOSE:
        return PAYMENT_REASONS[reason]
    return INVOICE_REASONS[reason] if family in INVOICES else REASONS[reason]


def _totals(amounts: Iterable[Money | None]) -> list[str]:
    """One total per currency, never added together."""
    sums: dict[str, Money] = {}
    for amount in amounts:
        if amount:
            sums[amount.currency] = sums[amount.currency].add(amount) if amount.currency in sums else amount
    return [shown(sums[code]) for code in sorted(sums)]


def _under(entry: Entry, limits: Mapping[str, Money]) -> bool:
    """Under the threshold of its currency. What has no amount is never small."""
    amount = entry.amount
    return amount is not None and amount.currency in limits and amount.amount < limits[amount.currency].amount


def _order(entry: Entry) -> tuple[Any, ...]:
    amount = entry.amount
    return (amount is None, amount.currency if amount else "", -amount.amount if amount else 0, entry.key)


def _shown(entry: Entry, new: Iterable[tuple[str, str, str]]) -> dict[str, Any]:
    return {
        "titre": entry.title,
        "client": entry.customer,
        "montant": shown(entry.amount) if entry.amount else None,
        "faits": entry.facts,
        "sources": entry.sources,
        "remarque": entry.remark,
        "nouveau": entry.identity in new,
    }


def causes(
    entries: Iterable[Entry], limits: Mapping[str, Money], new: frozenset[tuple[str, str, str]] = frozenset()
) -> list[dict[str, Any]]:
    """The entries grouped by cause, in the order of the reviews. Totals always count what is under the threshold."""
    groups: dict[tuple[str, str], list[Entry]] = defaultdict(list)
    for entry in entries:
        groups[entry.family, entry.reason].append(entry)
    rank = {family: place for place, family in enumerate(FAMILIES)}
    out = []
    for (family, reason), members in sorted(groups.items(), key=lambda g: (rank[g[0][0]], -len(g[1]), g[0][1])):
        small = [entry for entry in members if _under(entry, limits)]
        shown_ones = sorted((entry for entry in members if not _under(entry, limits)), key=_order)
        cause, _, action = _sentence(family, reason).partition(". ")
        out.append(
            {
                "cle": f"{family}.{reason or 'solde'}",
                "famille": FAMILIES[family],
                "cause": cause.rstrip("."),
                "geste": action,
                "ton": TONES.get(family, "Medium"),
                "nombre": len(members),
                "totaux": _totals(entry.amount for entry in members),
                "sous_seuil": {"nombre": len(small), "totaux": _totals(entry.amount for entry in small)},
                "au_dessus": len(shown_ones),
                "lignes": [_shown(entry, new) for entry in shown_ones[:MAX_SENT]],
            }
        )
    return out


def headline(entries: Iterable[Entry]) -> list[dict[str, Any]]:
    """Three figures that nobody may add together."""
    kept = list(entries)
    return [
        {
            "cle": family,
            "titre": title,
            "nombre": sum(entry.family == family for entry in kept),
            "totaux": _totals(entry.amount for entry in kept if entry.family == family),
        }
        for family, title in (("underbilled", "À facturer"), ("remind", "À relancer"), ("hold", "À ne pas relancer"))
    ]


def _safe(text: str) -> str:
    """A spreadsheet runs what starts like a formula."""
    return "'" + text if text.lstrip()[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def as_csv(result: Result) -> str:
    """Every finding, under the threshold or not, for a French spreadsheet."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(("à faire", "cause", "geste", "référence", "client", "montant", "devise", "sources"))
    rank = {family: place for place, family in enumerate(FAMILIES)}
    for entry in sorted(result.entries, key=lambda e: (rank[e.family], e.reason, _order(e))):
        cause, _, action = _sentence(entry.family, entry.reason).partition(". ")
        amount = entry.amount.to_wire()["amount"].replace(".", ",") if entry.amount else ""
        places = " | ".join(dict.fromkeys(place for _, place in entry.sources))
        texts = (FAMILIES[entry.family], cause, entry.remark or action, entry.title, entry.customer)
        code = entry.amount.currency if entry.amount else ""
        writer.writerow((*map(_safe, texts), amount, code, _safe(places)))
    return "\ufeff" + out.getvalue()
