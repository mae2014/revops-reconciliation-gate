"""Build the fictional Douala distributor used to develop the next contract model.

Everything is invented: the company, its customers, its amounts and the 5 % withholding. The records
below are written by hand, case by case, together with the answer a reviewer should reach. No engine code is
imported. `tests/test_douala.py` recomputes every answer from the files and compares it with the key.

    python tools/generate_douala.py            # rewrite scenarios/douala/
    python tools/generate_douala.py OUTPUT_DIR

Deterministic: no clock and no randomness. UTF-8, LF.
"""

from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 11, 30)
VAT = Decimal("0.1925")
INVOICE_DELAY = 5  # days allowed to invoice after the trigger
TERMS = 30  # days to pay
WHOLE_UNITS = {"XAF", "XOF"}
AFTER_BANK = ("Frais", "Retenue à la source", "Attestation reçue le")

COLUMNS = {
    "customers": ["customer_id", "name", "city", "parent_id"],
    "contracts": ["contract_id", "customer_id", "kind", "signed_on", "currency", "description"],
    "obligations": [
        "obligation_id",
        "contract_id",
        "trigger",
        "trigger_date",
        "proof",
        "amount_excl_tax",
        "currency",
        "invoice_by",
    ],
    "amendments": [
        "amendment_id",
        "obligation_id",
        "old_amount",
        "new_amount",
        "effective_on",
        "status",
        "approved_on",
    ],
    "invoices": ["invoice_id", "customer_id", "issued_on", "due_on", "currency", "status", "replaces"],
    "invoice_lines": ["line_id", "invoice_id", "obligation_id", "amount_excl_tax", "tax"],
    "credit_notes": ["credit_id", "line_id", "issued_on", "amount_excl_tax", "tax", "reason"],
    "payments": [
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
    ],
    "allocations": ["allocation_id", "payment_id", "invoice_id", "amount"],
    "withholdings": ["certificate_id", "invoice_id", "amount", "received_on"],
    "expected": ["case", "category", "entity_id", "amount", "currency", "contact", "why"],
    "cases": ["case", "customer_id", "title", "expects_finding"],
}


def text(amount: Decimal, currency: str) -> str:
    return f"{amount:.0f}" if currency in WHOLE_UNITS else f"{amount:.2f}"


class Books:
    """The company's records. Each method adds one document, as a clerk would file it."""

    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, str]]] = {name: [] for name in COLUMNS}

    def _add(self, table: str, prefix: str, **row: str) -> str:
        key = f"{prefix}-{len(self.rows[table]) + 1:03d}"
        self.rows[table].append({COLUMNS[table][0]: key, **row})
        return key

    def customer(self, name: str, city: str = "Douala", parent: str = "") -> str:
        return self._add("customers", "CLI", name=name, city=city, parent_id=parent)

    def contract(self, customer: str, kind: str, signed: date, description: str, currency: str = "XAF") -> str:
        return self._add(
            "contracts",
            "CTR",
            customer_id=customer,
            kind=kind,
            signed_on=signed.isoformat(),
            currency=currency,
            description=description,
        )

    def obligation(
        self, contract: str, trigger: str, on: date, amount: str, *, proof: str = "", currency: str = "XAF"
    ) -> str:
        return self._add(
            "obligations",
            "OBL",
            contract_id=contract,
            trigger=trigger,
            trigger_date=on.isoformat(),
            proof=proof,
            amount_excl_tax=text(Decimal(amount), currency),
            currency=currency,
            invoice_by=(on + timedelta(days=INVOICE_DELAY)).isoformat(),
        )

    def amendment(self, obligation: str, old: str, new: str, on: date, approved: date | None) -> str:
        return self._add(
            "amendments",
            "AVN",
            obligation_id=obligation,
            old_amount=old,
            new_amount=new,
            effective_on=on.isoformat(),
            status="approved" if approved else "pending",
            approved_on=approved.isoformat() if approved else "",
        )

    def invoice(
        self,
        customer: str,
        on: date,
        lines: list[tuple[str, str]],
        *,
        currency: str = "XAF",
        vat: bool = True,
        status: str = "issued",
        replaces: str = "",
    ) -> str:
        key = self._add(
            "invoices",
            "FAC",
            customer_id=customer,
            issued_on=on.isoformat(),
            due_on=(on + timedelta(days=TERMS)).isoformat(),
            currency=currency,
            status=status,
            replaces=replaces,
        )
        for obligation, amount in lines:
            net = Decimal(amount)
            self._add(
                "invoice_lines",
                "LIG",
                invoice_id=key,
                obligation_id=obligation,
                amount_excl_tax=text(net, currency),
                tax=text(net * VAT if vat else Decimal(0), currency),
            )
        return key

    def credit(self, invoice: str, on: date, amount: str, reason: str) -> str:
        line = next(row["line_id"] for row in self.rows["invoice_lines"] if row["invoice_id"] == invoice)
        net = Decimal(amount)
        return self._add(
            "credit_notes",
            "AVO",
            line_id=line,
            issued_on=on.isoformat(),
            amount_excl_tax=text(net, "XAF"),
            tax=text(net * VAT, "XAF"),
            reason=reason,
        )

    def payment(
        self,
        customer: str,
        on: date,
        gross: str,
        to: list[tuple[str, str]],
        *,
        currency: str = "XAF",
        channel: str = "bank_transfer",
        status: str = "settled",
        fee: str = "0",
        reference: str | None = None,
        withheld: str = "0",
    ) -> str:
        key = self._add(
            "payments",
            "REG",
            customer_id=customer,
            paid_on=on.isoformat(),
            gross_amount=text(Decimal(gross), currency),
            fee=text(Decimal(fee), currency),
            currency=currency,
            channel=channel,
            status=status,
            reference=" ".join(invoice for invoice, _ in to) if reference is None else reference,
            withholding_claimed=text(Decimal(withheld), currency),
        )
        for invoice, amount in to:
            self._add("allocations", "AFF", payment_id=key, invoice_id=invoice, amount=text(Decimal(amount), currency))
        return key

    def case(self, key: str, customer: str, title: str, *answers: tuple[str, str, str, str, str, str]) -> None:
        """Close a case with its answers: (category, entity, amount, currency, contact, why)."""
        self.rows["cases"].append(
            {"case": key, "customer_id": customer, "title": title, "expects_finding": "yes" if answers else "no"}
        )
        for answer in answers:
            self.rows["expected"].append(dict(zip(COLUMNS["expected"], (key, *answer), strict=True)))


def everyday_business(b: Books) -> None:
    """The customers with nothing to report. A useful control stays silent about them."""
    names = ["Garage Bonaloka", "Clinique des Palmiers", "Hôtel du Fleuve", "Scierie Mbanga", "Lycée Horizon"]
    for i, name in enumerate(names):
        customer = b.customer(f"{name} (fictif)")
        contract = b.contract(
            customer, "maintenance", date(2025, 12, 15), "Entretien trimestriel du groupe électrogène"
        )
        for month in (1, 4, 7, 10):
            start = date(2026, month, 1)
            amount = str(400_000 + 80_000 * i)
            due = b.obligation(contract, "schedule", start, amount)
            invoice = b.invoice(customer, start + timedelta(days=2), [(due, amount)])
            total = str(Decimal(amount) * (1 + VAT))
            b.payment(customer, start + timedelta(days=20 + i), total, [(invoice, total)])
    names = ["Boulangerie Akwa Nord", "Chantier Naval Essengue", "Pharmacie du Rond-Point", "Imprimerie Deïdo"]
    for i, name in enumerate(names):
        customer = b.customer(f"{name} (fictif)")
        contract = b.contract(customer, "sale", date(2026, 8, 3), "Vente de matériel, facturable à la livraison")
        delivered = date(2026, 9, 7 + i)
        amount = str(1_200_000 + 400_000 * i)
        due = b.obligation(contract, "delivery", delivered, amount, proof=f"BL-{2100 + i}")
        invoice = b.invoice(customer, delivered + timedelta(days=1), [(due, amount)])
        total = str(Decimal(amount) * (1 + VAT))
        b.payment(customer, delivered + timedelta(days=25), total, [(invoice, total)], channel="cheque")


def sale(b: Books, name: str, amount: str, delivered: date, proof: str) -> tuple[str, str]:
    """One customer, one delivery, one amount. Returns the customer and the obligation."""
    customer = b.customer(f"{name} (fictif)")
    contract = b.contract(
        customer, "sale", delivered - timedelta(days=30), "Vente de matériel, facturable à la livraison"
    )
    return customer, b.obligation(contract, "delivery", delivered, amount, proof=proof)


def billing_cases(b: Books) -> None:
    """Was everything the contract allows invoiced, once and at the right price?"""
    c = b.customer("Atelier Rhône Export (fictif)", "Lyon")
    k = b.contract(c, "service", date(2026, 7, 1), "Contrat annuel, une seule facture de 100 000 EUR", "EUR")
    o = b.obligation(k, "schedule", date(2026, 9, 1), "100000", currency="EUR")
    f = b.invoice(c, date(2026, 9, 2), [(o, "92000")], currency="EUR", vat=False)
    b.payment(c, date(2026, 9, 28), "85000", [(f, "85000")], currency="EUR")
    b.case(
        "D01",
        c,
        "Contrat de 100 000 EUR facturé 92 000 et payé 85 000",
        ("underbilled", o, "8000.00", "EUR", "none", "Facture inférieure au prix signé, sans avenant."),
        ("open_balance", f, "7000.00", "EUR", "allowed", "Facture échue, payée en partie."),
    )

    c, o = sale(b, "Ciments Ngodi", "4800000", date(2026, 10, 12), "BL-3001")
    b.case(
        "D02",
        c,
        "Matériel livré, jamais facturé",
        ("underbilled", o, "4800000", "XAF", "none", "Bon de livraison signé, aucune facture."),
    )

    c, _ = sale(b, "Pêcheries Youpwé", "3200000", date(2026, 12, 10), "")
    b.case("D03", c, "Livraison prévue après la date du contrôle")

    c, o = sale(b, "Transit Wouri", "6000000", date(2026, 9, 21), "BL-3003")
    b.amendment(o, "6000000", "5600000", date(2026, 9, 15), date(2026, 9, 16))
    f = b.invoice(c, date(2026, 9, 22), [(o, "5600000")])
    b.payment(c, date(2026, 10, 19), "6678000", [(f, "6678000")])
    b.case("D04", c, "Baisse de prix approuvée avant la facture")

    c, o = sale(b, "Brasserie du Littoral", "5600000", date(2026, 9, 23), "BL-3004")
    b.amendment(o, "5600000", "5200000", date(2026, 9, 20), None)
    f = b.invoice(c, date(2026, 9, 24), [(o, "5200000")])
    b.payment(c, date(2026, 10, 20), "6201000", [(f, "6201000")])
    b.case(
        "D05",
        c,
        "Baisse de prix appliquée, mais jamais approuvée",
        ("to_justify", o, "400000", "XAF", "none", "Avenant en attente : faire approuver la baisse ou facturer."),
    )

    c, o = sale(b, "Quincaillerie New Bell", "2000000", date(2026, 9, 8), "BL-3005")
    b.amendment(o, "2000000", "1600000", date(2026, 10, 1), date(2026, 10, 2))
    f = b.invoice(c, date(2026, 9, 9), [(o, "2000000")])
    b.credit(f, date(2026, 10, 3), "400000", "Retour de deux pompes")
    b.payment(c, date(2026, 10, 8), "1908000", [(f, "1908000")])
    b.case("D06", c, "Retour de matériel, avoir et baisse de prix approuvée")


def billing_disputes(b: Books) -> None:
    """Credits, duplicates, forgotten periods, missing proof and mixed currencies."""
    c, o = sale(b, "Station Bépanda", "2000000", date(2026, 9, 10), "BL-3006")
    f = b.invoice(c, date(2026, 9, 11), [(o, "2000000")])
    b.credit(f, date(2026, 10, 5), "400000", "Geste commercial")
    b.payment(c, date(2026, 10, 9), "1908000", [(f, "1908000")])
    b.case(
        "D07",
        c,
        "Avoir accordé sans accord sur le prix",
        ("to_justify", o, "400000", "XAF", "none", "Avoir sans avenant : retrouver qui a accepté la baisse."),
    )

    c, o = sale(b, "Polyclinique Makepe", "1600000", date(2026, 9, 14), "BL-3007")
    f = b.invoice(c, date(2026, 9, 15), [(o, "1600000")])
    b.payment(c, date(2026, 10, 12), "1908000", [(f, "1908000")])
    f2 = b.invoice(c, date(2026, 9, 17), [(o, "1600000")])
    b.case(
        "D08",
        c,
        "La même livraison facturée deux fois",
        ("overbilled", o, "1600000", "XAF", "none", "Deux factures pour un seul bon de livraison."),
        ("open_balance", f2, "1908000", "XAF", "suspended", "Doublon : à annuler, surtout pas à relancer."),
    )

    c = b.customer("Résidence Bonapriso (fictif)")
    k = b.contract(c, "maintenance", date(2025, 12, 20), "Entretien trimestriel de la climatisation")
    missing = []
    for month in (1, 4, 7, 10):
        start = date(2026, month, 1)
        o = b.obligation(k, "schedule", start, "600000")
        if month < 7:
            f = b.invoice(c, start + timedelta(days=3), [(o, "600000")])
            b.payment(c, start + timedelta(days=24), "715500", [(f, "715500")])
        else:
            missing.append(o)
    b.case(
        "D09",
        c,
        "Entretien assuré, facturation arrêtée en juillet",
        ("underbilled", missing[0], "600000", "XAF", "none", "Troisième trimestre non facturé."),
        ("underbilled", missing[1], "600000", "XAF", "none", "Quatrième trimestre non facturé."),
    )

    c = b.customer("Port Sec de Bonabéri (fictif)")
    k = b.contract(c, "project", date(2026, 6, 1), "Installation d'une station de pompage, payée par étape")
    o = b.obligation(k, "milestone", date(2026, 10, 15), "8000000")
    b.case(
        "D10",
        c,
        "Étape de chantier annoncée terminée, sans procès-verbal",
        ("to_review", o, "", "XAF", "none", "Demander le procès-verbal avant de chiffrer quoi que ce soit."),
    )

    c = b.customer("Froid Lagune (fictif)", "Abidjan")
    k = b.contract(c, "sale", date(2026, 10, 2), "Vente en francs CFA d'Afrique de l'Ouest", "XOF")
    o = b.obligation(k, "delivery", date(2026, 11, 9), "3000000", proof="BL-3010", currency="XOF")
    b.invoice(c, date(2026, 11, 10), [(o, "3000000")], vat=False)
    b.case(
        "D11",
        c,
        "Contrat en XOF, facture en XAF",
        ("to_review", o, "", "XOF", "none", "Deux monnaies différentes : ne rien soustraire, corriger la facture."),
    )

    c = b.customer("Nyali Cold Rooms (fictional)", "Mombasa")
    k = b.contract(c, "sale", date(2026, 9, 1), "Sale billed on delivery", "KES")
    o = b.obligation(k, "delivery", date(2026, 9, 29), "1250000.50", proof="DN-3011", currency="KES")
    f = b.invoice(c, date(2026, 9, 30), [(o, "1250000.50")], currency="KES", vat=False)
    b.payment(c, date(2026, 10, 26), "1250000.50", [(f, "1250000.50")], currency="KES")
    b.case("D12", c, "Montant en shillings avec des centimes")


def cash_cases(b: Books) -> None:
    """Did the money arrive, in how many payments, and net of what?"""
    c, o = sale(b, "Menuiserie Logbaba", "1200000", date(2026, 9, 2), "BL-3101")
    k = b.contract(c, "sale", date(2026, 8, 5), "Seconde commande")
    o2 = b.obligation(k, "delivery", date(2026, 9, 4), "800000", proof="BL-3102")
    f, f2 = b.invoice(c, date(2026, 9, 3), [(o, "1200000")]), b.invoice(c, date(2026, 9, 5), [(o2, "800000")])
    p = b.payment(c, date(2026, 9, 30), "2500000", [(f, "1431000"), (f2, "954000")])
    b.case(
        "D13",
        c,
        "Un virement pour deux factures, avec un trop-versé",
        ("unapplied_cash", p, "115000", "XAF", "none", "Reste à affecter ou à rendre, après accord du client."),
    )

    c, o = sale(b, "Auto-école Ndokoti", "1000000", date(2026, 9, 3), "BL-3103")
    f = b.invoice(c, date(2026, 9, 4), [(o, "1000000")])
    b.payment(c, date(2026, 9, 20), "600000", [(f, "600000")], channel="cheque")
    b.payment(c, date(2026, 10, 1), "592500", [(f, "592500")])
    b.case("D14", c, "Une facture payée en deux fois")

    c, o = sale(b, "Société des Eaux de Kribi", "4000000", date(2026, 9, 9), "BL-3104")
    f = b.invoice(c, date(2026, 9, 10), [(o, "4000000")])
    b.payment(c, date(2026, 10, 7), "4570000", [(f, "4570000")], withheld="200000")
    b._add("withholdings", "ATT", invoice_id=f, amount="200000", received_on="2026-10-15")
    b.case("D15", c, "Retenue à la source, attestation reçue")

    c, o = sale(b, "Aciérie de la Dibamba", "4000000", date(2026, 9, 11), "BL-3105")
    f = b.invoice(c, date(2026, 9, 12), [(o, "4000000")])
    b.payment(c, date(2026, 10, 9), "4570000", [(f, "4570000")], withheld="200000")
    b.case(
        "D16",
        c,
        "Retenue à la source, attestation manquante",
        ("open_balance", f, "200000", "XAF", "suspended", "Réclamer l'attestation, pas un paiement."),
    )

    c, o = sale(b, "Salon Bonamoussadi", "400000", date(2026, 10, 5), "BL-3106")
    f = b.invoice(c, date(2026, 10, 6), [(o, "400000")])
    b.payment(c, date(2026, 10, 7), "477000", [(f, "477000")], channel="mobile_money", fee="4770")
    b.case("D17", c, "Paiement mobile : 477 000 payés, 472 230 reçus après frais")


def collection_cases(b: Books) -> None:
    """Late, on its way, misfiled, paid by someone else or bounced: who may be reminded?"""
    c, o = sale(b, "Cabinet Géo-Wouri", "800000", date(2026, 10, 14), "BL-3107")
    f = b.invoice(c, date(2026, 10, 15), [(o, "800000")])
    b.payment(c, date(2026, 11, 28), "954000", [(f, "954000")], status="pending")
    b.case(
        "D18",
        c,
        "Virement déjà parti, pas encore reçu",
        ("open_balance", f, "954000", "XAF", "suspended", "Attendre la confirmation de la banque."),
    )

    c, o = sale(b, "Grossiste Mboppi", "2400000", date(2026, 9, 14), "BL-3108")
    f = b.invoice(c, date(2026, 9, 15), [(o, "2400000")])
    b.payment(c, date(2026, 10, 16), "1000000", [(f, "1000000")])
    b.case(
        "D19",
        c,
        "Vrai retard de paiement",
        ("open_balance", f, "1862000", "XAF", "allowed", "Échue depuis octobre, aucun paiement en route."),
    )

    c, o = sale(b, "Savonnerie Bassa", "1200000", date(2026, 9, 16), "BL-3109")
    f = b.invoice(c, date(2026, 9, 17), [(o, "1200000")], status="void")
    p = b.payment(c, date(2026, 10, 14), "1431000", [(f, "1431000")])
    f2 = b.invoice(c, date(2026, 9, 18), [(o, "1200000")], replaces=f)
    b.case(
        "D20",
        c,
        "Le client a payé l'ancienne facture, annulée puis remplacée",
        ("unapplied_cash", p, "1431000", "XAF", "none", "Paiement à rattacher à la nouvelle facture."),
        ("open_balance", f2, "1431000", "XAF", "suspended", "Le client a déjà payé : ne pas relancer."),
    )

    c, o = sale(b, "Coopérative Njombé", "600000", date(2026, 9, 24), "BL-3110")
    f = b.invoice(c, date(2026, 9, 25), [(o, "600000")])
    p = b.payment(c, date(2026, 10, 22), "715500", [], reference="VIREMENT DIVERS")
    b.case(
        "D21",
        c,
        "Paiement reçu sans numéro de facture",
        ("unapplied_cash", p, "715500", "XAF", "none", "Même montant qu'une facture : un indice, pas une preuve."),
        ("open_balance", f, "715500", "XAF", "suspended", "Demander au client ce que ce virement règle."),
    )

    parent = b.customer("Groupe Sanaga Holding (fictif)")
    c = b.customer("Sanaga Logistique (fictif)", parent=parent)
    k = b.contract(c, "sale", date(2026, 8, 28), "Vente de matériel, facturable à la livraison")
    o = b.obligation(k, "delivery", date(2026, 9, 28), "1000000", proof="BL-3111")
    f = b.invoice(c, date(2026, 9, 29), [(o, "1000000")])
    p = b.payment(parent, date(2026, 10, 27), "1192500", [(f, "1192500")])
    b.case(
        "D22",
        c,
        "La maison mère paie la facture de sa filiale",
        ("unapplied_cash", p, "1192500", "XAF", "none", "Demander au groupe une confirmation écrite."),
        ("open_balance", f, "1192500", "XAF", "suspended", "Payée par une autre société : à confirmer d'abord."),
    )

    c, o = sale(b, "Papeterie Koumassi", "1600000", date(2026, 11, 16), "BL-3112")
    b.invoice(c, date(2026, 11, 17), [(o, "1600000")])
    b.case("D23", c, "Facture ouverte, pas encore échue")

    c, o = sale(b, "Entrepôt PK14", "800000", date(2026, 9, 30), "BL-3113")
    f = b.invoice(c, date(2026, 10, 1), [(o, "800000")])
    b.payment(c, date(2026, 10, 28), "954000", [(f, "954000")], channel="cheque", status="reversed")
    b.case(
        "D24",
        c,
        "Chèque rejeté par la banque",
        ("open_balance", f, "954000", "XAF", "allowed", "Le chèque est revenu impayé."),
    )


# ---- What the client would really send: three spreadsheets, kept by hand -------------------------------


def grouped(amount: str, style: int) -> str:
    """The same amount, typed three ways. Decimals keep a comma, as in a French spreadsheet."""
    whole, _, cents = amount.partition(".")
    spaced = f"{int(whole):,}"
    shown = (spaced.replace(",", " "), whole, spaced.replace(",", "."))[style % 3]
    return shown + (f",{cents}" if cents else "")


def french_date(iso: str, style: int) -> str:
    y, m, d = iso.split("-")
    return (f"{d}/{m}/{y}", iso, f"{d}-{m}-{y}")[style % 3]


def messy_name(name: str, style: int) -> str:
    return (name, name.upper(), name.replace("é", "e").replace("è", "e") + " ", name.replace(" ", "  "))[style % 4]


def exports(b: Books) -> dict[str, list[list[str]]]:
    names = {row["customer_id"]: row["name"] for row in b.rows["customers"]}
    contracts = {row["contract_id"]: row for row in b.rows["contracts"]}
    amended = {row["obligation_id"]: row for row in b.rows["amendments"]}
    billable = {"schedule": "à date", "delivery": "à la livraison", "milestone": "à l'étape"}
    papers = {row["invoice_id"]: row["received_on"] for row in b.rows["withholdings"]}
    out: dict[str, list[list[str]]] = {
        "contrats": [
            [
                "N° contrat",
                "Client",
                "Objet",
                "Facturable",
                "Échéance ou livraison",
                "Preuve",
                "Montant HT",
                "Devise",
                "Note",
            ]
        ],
        "factures": [["N° facture", "Date", "Client", "N° contrat", "HT", "TVA", "Devise", "Échéance", "Observation"]],
        "paiements": [
            # The last three are what a bank does not say.
            ["Date", "Libellé", "Client", "Crédit", "Devise", "Mode", "Statut", *AFTER_BANK]
        ],
    }
    for i, row in enumerate(b.rows["obligations"]):
        contract = contracts[row["contract_id"]]
        change = amended.get(row["obligation_id"])
        note = ""
        if change:
            state = "OK direction" if change["status"] == "approved" else "à valider"
            note = f"nouveau prix {change['new_amount']} ({state})"
        out["contrats"].append(
            [
                contract["contract_id"],
                messy_name(names[contract["customer_id"]], i),
                contract["description"],
                billable[row["trigger"]],
                french_date(row["trigger_date"], i),
                row["proof"],
                grouped(row["amount_excl_tax"], i),
                row["currency"],
                note,
            ]
        )
    owner = {row["obligation_id"]: row["contract_id"] for row in b.rows["obligations"]}
    invoices = {row["invoice_id"]: row for row in b.rows["invoices"]}
    for i, line in enumerate(b.rows["invoice_lines"]):
        inv = invoices[line["invoice_id"]]
        note = "ANNULÉE" if inv["status"] == "void" else (f"remplace {inv['replaces']}" if inv["replaces"] else "")
        out["factures"].append(
            [
                inv["invoice_id"],
                french_date(inv["issued_on"], i),
                messy_name(names[inv["customer_id"]], i + 1),
                owner[line["obligation_id"]],
                grouped(line["amount_excl_tax"], i),
                grouped(line["tax"], i),
                inv["currency"],
                french_date(inv["due_on"], i),
                note,
            ]
        )
    lines = {row["line_id"]: row for row in b.rows["invoice_lines"]}
    for i, credit in enumerate(b.rows["credit_notes"]):
        inv = invoices[lines[credit["line_id"]]["invoice_id"]]
        out["factures"].append(
            [
                credit["credit_id"],
                french_date(credit["issued_on"], i),
                names[inv["customer_id"]],
                "",
                "-" + grouped(credit["amount_excl_tax"], i),
                "-" + grouped(credit["tax"], i),
                inv["currency"],
                "",
                f"avoir sur {inv['invoice_id']} : {credit['reason']}",
            ]
        )
    out["factures"].append(out["factures"][5][:])  # the same line pasted twice
    modes = {"bank_transfer": "VIR", "cheque": "CHQ", "mobile_money": "Mobile"}
    states = {"settled": "", "pending": "en cours", "reversed": "REJETÉ"}
    for i, pay in enumerate(b.rows["payments"]):
        received = Decimal(pay["gross_amount"]) - Decimal(pay["fee"])  # the bank only shows the net
        out["paiements"].append(
            [
                french_date(pay["paid_on"], i),
                pay["reference"] or "REMISE",
                messy_name(names[pay["customer_id"]], i + 2),
                grouped(text(received, pay["currency"]), i),
                pay["currency"],
                modes[pay["channel"]],
                states[pay["status"]],
                pay["fee"] if pay["channel"] == "mobile_money" else "",
                grouped(pay["withholding_claimed"], i) if Decimal(pay["withholding_claimed"]) else "",
                french_date(papers[pay["reference"]], i) if pay["reference"] in papers else "",
            ]
        )
    return out


def build() -> Books:
    b = Books()
    everyday_business(b)
    billing_cases(b)
    billing_disputes(b)
    cash_cases(b)
    collection_cases(b)
    return b


def main(argv: list[str]) -> int:
    folder = Path(argv[1]) if len(argv) > 1 else ROOT / "scenarios" / "douala"
    b = build()
    for sub in ("records", "exports"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    for table, columns in COLUMNS.items():
        place = folder if table in ("expected", "cases") else folder / "records"
        with (place / f"{table}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(b.rows[table])
    for name, rows in exports(b).items():
        with (folder / "exports" / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, delimiter=";", lineterminator="\n").writerows(rows)
    print({name: len(rows) for name, rows in b.rows.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
