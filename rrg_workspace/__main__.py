"""`python -m rrg_workspace FOLDER --date YYYY-MM-DD`: the two reviews, in French. Writes nothing."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from .billing import FINDINGS, Decision, Finding, Kind, review
from .cash import CashReview, InvoiceKind, review_cash
from .money import SUPPORTED_CURRENCIES, Money
from .records import Records, RecordsRefusedError, load

DONE, REFUSED = 0, 1
SHOWN = 20
TITLES: dict[Kind, str] = {
    "underbilled": "À facturer",
    "to_justify": "À justifier",
    "overbilled": "Facturé en trop",
    "to_review": "À instruire, sans montant",
}
REASONS = {
    "never_invoiced": "Aucune facture. Vérifier, puis facturer.",
    "short_invoice": "Facture inférieure au prix convenu. Chercher un avenant ou facturer la différence.",
    "reduction_not_approved": "Baisse de prix en attente. La faire approuver, ou facturer.",
    "credit_without_amendment": "Avoir sans accord sur le prix. Retrouver qui a accepté la baisse.",
    "repeated_amount": "Le même montant est facturé deux fois. Annuler le doublon, ne pas relancer.",
    "above_price": "Facturé au-dessus du prix convenu. Corriger la facture.",
    "invoiced_before_trigger": "Facturé avant la date prévue. Vérifier le contrat.",
    "missing_proof": "Preuve de livraison ou de réception manquante. La demander d'abord.",
    "currency_conflict": "La facture et le contrat n'ont pas la même monnaie. Ne rien soustraire.",
    "customer_conflict": "La facture est au nom d'un autre client.",
    "amendment_conflict": "Les avenants ne se suivent pas. Retrouver le bon prix.",
    "credit_above_line": "L'avoir dépasse la facture. Le vérifier.",
}

INVOICES: dict[InvoiceKind, str] = {
    "remind": "Factures en retard que vous pouvez relancer",
    "hold": "Factures en retard à NE PAS relancer pour l'instant",
    "credit_balance": "Clients à qui l'on doit peut-être de l'argent",
}
INVOICE_REASONS = {
    "unpaid": "Aucun paiement reçu ni annoncé.",
    "partly_paid": "Payée en partie. Le reste est dû.",
    "payment_returned": "Le paiement est revenu impayé.",
    "billing_disputed": "La facture est à corriger d'abord, voir le contrôle de facturation.",
    "paid_by_other_company": "Payée par une autre société. Demander une confirmation écrite.",
    "payment_pending": "Un paiement est en route. Attendre la banque.",
    "payment_to_correct": "Un paiement est mal affecté : autre monnaie ou montant trop élevé. Le corriger.",
    "certificate_missing": "Retenue à la source. Réclamer l'attestation, pas un paiement.",
    "unmatched_cash": "Ce client a déjà envoyé de l'argent qui n'est pas rattaché. Le rattacher d'abord.",
    "line_set_aside": "Un paiement mis de côté peut venir de ce client. Le corriger d'abord.",
    "": "Trop payé, souvent après un avoir. Vérifier, puis rendre ou déduire avec son accord.",
}
PAYMENT_REASONS = {
    "above_payment": "On a affecté plus que la somme reçue.",
    "other_company": "Payé par une autre société que le client facturé.",
    "other_currency": "La facture est dans une autre monnaie.",
    "invoice_not_valid": "La facture payée est annulée ou pas encore émise.",
    "above_invoice": "On a affecté plus que le montant de la facture.",
    "no_invoice": "Aucune facture indiquée. Demander au client ce qu'il règle.",
    "remainder": "Reste après paiement des factures. À affecter ou à rendre, avec l'accord du client.",
}


def shown(money: Money) -> str:
    whole, _, cents = money.to_wire()["amount"].partition(".")
    return f"{int(whole):,}".replace(",", " ") + (f",{cents}" if cents else "") + f" {money.currency}"


def totals(amounts: list[Money]) -> str:
    """One total per currency. Currencies are never added together."""
    sums: dict[str, Money] = {}
    for amount in amounts:
        sums[amount.currency] = sums[amount.currency].add(amount) if amount.currency in sums else amount
    return " (" + " · ".join(shown(sums[code]) for code in sorted(sums)) + ")" if sums else ""


def section(title: str, rows: list[tuple[str, str, Money | None, str]]) -> list[str]:
    """`rows`: identifier, customer, amount or None, sentence."""
    out = ["", f"{title} : {len(rows)}{totals([amount for _, _, amount, _ in rows if amount])}"]
    for key, name, amount, sentence in rows:
        out += [f"  {key}  {name} : {shown(amount) if amount else 'sans montant'}", f"      {sentence}"]
    return out


def billing_report(records: Records, decisions: tuple[Decision, ...]) -> list[str]:
    owner = {due.key: records.customers[due.customer_id] for due in records.books.obligations}
    by_kind: dict[Kind, list[Finding]] = defaultdict(list)
    for decision in decisions:
        for finding in decision.findings:
            by_kind[finding.kind].append(finding)
    out = [f"1. FACTURATION, hors taxes : {len(decisions)} montants à facturer vérifiés."]
    for kind in FINDINGS:
        found = by_kind[kind]
        out += section(
            TITLES[kind], [(f.obligation_id, owner[f.obligation_id], f.amount, REASONS[f.reason]) for f in found]
        )
    quiet = len(by_kind["matched"]) + len(by_kind["open"]) + len(by_kind["not_triggered"])
    return [*out, "", f"Rien à signaler : {quiet}."]


def cash_report(records: Records, found: CashReview) -> list[str]:
    billed_to = {i.key: records.customers[i.customer_id] for i in records.cash.invoices}
    paid_by = {p.key: records.customers[p.customer_id] for p in records.cash.payments}
    out = [f"2. PAIEMENTS, taxes comprises : {len(found.invoices)} factures vérifiées."]
    for kind, title in INVOICES.items():
        out += section(
            title,
            [
                (
                    d.invoice_id,
                    billed_to[d.invoice_id],
                    d.remaining if d.remaining.amount > 0 else d.remaining.negated(),
                    INVOICE_REASONS[d.reason],
                )
                for d in found.invoices
                if d.kind == kind
            ],
        )
    loose = [p for p in found.payments if not p.matched]
    out += section(
        "Argent reçu, à rattacher",
        [
            (p.payment_id, paid_by[p.payment_id], p.left, records.remarks.get(p.payment_id, PAYMENT_REASONS[p.reason]))
            for p in loose
        ],
    )
    quiet = sum(d.kind in ("settled", "not_due") for d in found.invoices)
    return [*out, "", f"Factures réglées ou pas encore échues : {quiet}."]


def report(records: Records, cutoff: date) -> str:
    zero = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
    decisions = review(records.books, cutoff, zero)
    cash = review_cash(records.cash, records.books, decisions, cutoff, zero, suspended=records.suspended)
    return "\n".join(
        [
            f"Contrôle au {cutoff:%d/%m/%Y}",
            "",
            *billing_report(records, decisions),
            "",
            *cash_report(records, cash),
            "",
            "Chaque montant est une piste à vérifier. Ne pas additionner les deux parties.",
            "Une personne décide de chaque relance. Rien n'est envoyé.",
        ]
    )


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date attendue, par exemple 2026-11-30") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m rrg_workspace", description="Contrôle de la facturation et des paiements."
    )
    parser.add_argument("dossier", type=Path)
    parser.add_argument("--date", required=True, type=_day, help="date du contrôle, par exemple 2026-11-30")
    args = parser.parse_args(argv)
    try:
        records = load(args.dossier)
    except RecordsRefusedError as exc:
        print(f"Fichiers refusés : {len(exc.anomalies)} anomalie(s). Aucun résultat.", file=sys.stderr)
        for a in exc.anomalies[:SHOWN]:
            place = " · ".join(part for part in (a.file, f"ligne {a.line}" if a.line else "", a.column) if part)
            print(f"  {place} : attendu {a.expected}", file=sys.stderr)
        return REFUSED
    print(report(records, args.date))
    return DONE


if __name__ == "__main__":
    raise SystemExit(main())
