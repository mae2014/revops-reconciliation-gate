"""`python -m rrg_workspace FOLDER --date YYYY-MM-DD`: the billing review, in French. Writes nothing."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from .billing import FINDINGS, Finding, Kind, review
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


def shown(money: Money) -> str:
    whole, _, cents = money.to_wire()["amount"].partition(".")
    return f"{int(whole):,}".replace(",", " ") + (f",{cents}" if cents else "") + f" {money.currency}"


def report(records: Records, cutoff: date) -> str:
    zero = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
    decisions = review(records.books, cutoff, zero)
    owner = {due.key: records.customers[due.customer_id] for due in records.books.obligations}
    by_kind: dict[Kind, list[Finding]] = defaultdict(list)
    for decision in decisions:
        for finding in decision.findings:
            by_kind[finding.kind].append(finding)
    out = [f"Contrôle de facturation au {cutoff:%d/%m/%Y} : {len(decisions)} montants à facturer vérifiés."]
    for kind in FINDINGS:
        totals: dict[str, Money] = {}
        for finding in by_kind[kind]:
            if finding.amount:
                code = finding.amount.currency
                totals[code] = totals.get(code, zero[code]).add(finding.amount)
        total = " · ".join(shown(totals[code]) for code in sorted(totals))
        out += ["", f"{TITLES[kind]} : {len(by_kind[kind])}" + (f" ({total})" if total else "")]
        for finding in by_kind[kind]:
            amount = shown(finding.amount) if finding.amount else "sans montant"
            out.append(f"  {finding.obligation_id}  {owner[finding.obligation_id]} : {amount}")
            out.append(f"      {REASONS[finding.reason]}")
    quiet = len(by_kind["matched"]) + len(by_kind["open"]) + len(by_kind["not_triggered"])
    out += [
        "",
        f"Rien à signaler : {quiet}.",
        "Chaque montant est une piste à vérifier, hors taxes. Aucun paiement n'est lu.",
    ]
    return "\n".join(out)


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date attendue, par exemple 2026-11-30") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rrg_workspace", description="Contrôle de facturation.")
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
