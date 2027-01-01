"""What an unknown header most likely is. Only ever a proposal: a person confirms it. See docs/local-app.md."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from .catalogue import plain
from .tables import CONTRACTS, INVOICES, NEEDED, RECEIPTS, heading

_CUSTOMER = (
    "nomclient nomduclient clientnom raisonsociale societe entreprise tiers compte nom acheteur debiteur payeur "
    "customer customername accountname account company"
)
_CONTRACT = (
    "refcontrat referencecontrat codecontrat idcontrat marche boncommande boncommandeclient commande refcommande "
    "affaire naffaire numeroaffaire dossier ndossier devis ndevis projet contractid contractnumber contract dealid"
)
_CURRENCY = "monnaie currency dev deviseiso"
# Strongest first. A word that could be with or without tax is never proposed for an amount that must be without.
WORDS: dict[str, dict[str, str]] = {
    CONTRACTS: {
        "contract": _CONTRACT + " numero n reference ref",
        "customer": _CUSTOMER,
        "trigger": "declencheur typefacturation conditionfacturation evenement jalon",
        "due": "echeance datelivraison datedelivraison livraison dateecheance datedecheance datefacturation "
        "datedefacturation dateprevue datecontrat datedebut duedate",
        "net": "montanthorstaxe montanthorstaxes horstaxe horstaxes totalht prixht valeurht montantcontrat "
        "montantducontrat montant prix valeur netamount amountexcltax",
        "currency": _CURRENCY,
        "proof": "bonlivraison bondelivraison bl pv procesverbal",
        "note": "commentaire commentaires remarque remarques observation observations",
    },
    INVOICES: {
        "invoice": "reffacture referencefacture idfacture numero n invoicenumber invoiceno invoiceid invoice piece "
        "npiece reference ref",
        "date": "datefacture datedefacture datefacturation datedefacturation dateemission datedemission emisele "
        "invoicedate issuedate",
        "customer": _CUSTOMER,
        "contract": _CONTRACT,
        "net": "montanthorstaxe montanthorstaxes horstaxe horstaxes totalht baseht prixht netamount amountexcltax",
        "tax": "taxe taxes montanttaxe montanttaxes totaltva tax taxamount vat vatamount",
        "currency": _CURRENCY,
        "due": "dateecheance datedecheance datelimite datelimitepaiement payableavant apayeravant duedate",
        "note": "commentaire commentaires remarque remarques observations",
        "period": "periodefacturee moisfacture",
    },
    RECEIPTS: {
        "date": "datepaiement datedepaiement datereglement datedereglement dateoperation datevaleur datevirement "
        "dateencaissement paymentdate settlementdate paidon",
        "label": "motif nfacture facture reffacture referencefacture facturepayee invoiceid invoicenumber "
        "communication description objet detail details reference ref",
        "customer": _CUSTOMER,
        "amount": "montantpaye montantencaisse montantverse montantregle montantreglement sommerecue somme "
        "encaissement encaisse recu versement reglement paiement montant credits amount amountpaid paidamount total",
        "currency": _CURRENCY,
        "mode": "modepaiement modedepaiement modereglement modedereglement moyen moyenpaiement moyendepaiement "
        "typepaiement typedepaiement canal paymentmethod method type",
        "fee": "fraisoperateur commission commissions fee fees",
        "withheld": "retenuesource montantretenu withholding",
        "certificate": "dateattestation attestationrecue",
    },
}
KINDS = {"date": "date", "due": "date", "period": "date", "certificate": "date"} | dict.fromkeys(
    ("net", "tax", "amount", "fee", "withheld"), "number"
)
CODES = ("EUR", "USD", "GBP", "KES", "XAF", "XOF")
_TWO_CURRENCIES = {"fcfa", "cfa", "f", "francscfa", "franccfa"}
_DATE = re.compile(r"[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}([T ].*)?|[0-9]{1,2}[/.-][0-9]{1,2}[/.-][0-9]{4}([T ].*)?")
_NUMBER = re.compile(r"-?[0-9][0-9 .,'\u2019\u00a0\u202f\u2009]*€?")


def _all(samples: list[str], fits: Callable[[str], object]) -> bool:
    given = [text.strip() for text in samples if text.strip()]
    return bool(given) and all(fits(text) for text in given)


def _is_currency(text: str) -> bool:
    return text.upper() in CODES or plain(text) in ("€", "euro", "euros")


def _agrees(column: str, samples: list[str]) -> bool:
    """A title alone is not enough: the cells below must look like it."""
    if column == "currency":
        return _all(samples, _is_currency)
    kind = KINDS.get(column)
    return kind is None or _all(samples, (_DATE if kind == "date" else _NUMBER).fullmatch)


def ambiguous_currency(samples: list[str]) -> bool:
    """FCFA names two currencies: the person must say which."""
    given = [text for text in samples if text.strip()]
    return any(plain(text) in _TWO_CURRENCIES for text in given) and all(
        plain(text) in _TWO_CURRENCIES or _is_currency(text.strip()) for text in given
    )


def suggest(role: str, header: list[str], samples: list[list[str]], known: Mapping[str, int]) -> dict[str, int]:
    """Column -> position, for what `known` does not have. One header is never proposed twice."""
    titles = {i: heading(cell) for i, cell in enumerate(header) if heading(cell)}
    free = [i for i in titles if i not in known.values()]
    below = {i: [row[i] for row in samples if i < len(row)] for i in titles}
    found: dict[str, int] = {}

    def take(column: str, fitting: list[int]) -> None:
        found[column] = fitting[0]
        free.remove(fitting[0])

    wanted = [column for column in WORDS[role] if column not in known]
    for column in wanted:
        fits = (
            [i for i in free if titles[i] == word and _agrees(column, below[i])] for word in WORDS[role][column].split()
        )
        if fitting := next((places for places in fits if len(places) == 1), None):
            take(column, fitting)
    # The cells can be enough, when only one column left has this shape and only one need is left for it.
    missing = [column for column in NEEDED[role] if column not in known and column not in found]
    shapes: tuple[tuple[str, Callable[[str], object]], ...] = (
        ("currency", _is_currency),
        ("date", _DATE.fullmatch),
        ("number", _NUMBER.fullmatch),
    )
    for kind, shape in shapes:
        needs = [column for column in missing if KINDS.get(column, column) == kind]
        fitting = [i for i in free if _all(below[i], shape) and not _has_tax(titles[i])]
        # An amount is proposed this way for receipts only: elsewhere it could be with tax.
        if len(needs) == len(fitting) == 1 and (kind != "number" or role == RECEIPTS):
            take(needs[0], fitting)
    return found


def _has_tax(title: str) -> bool:
    return "ttc" in title or "solde" in title
