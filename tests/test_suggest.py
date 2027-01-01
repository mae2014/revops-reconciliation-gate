"""Columns found under other titles, and answers for a whole table: docs/local-app.md, "The journey"."""

import pytest

from local_app.gate import RefusedError
from onboarding.suggest import WORDS, suggest
from onboarding.tables import AFTER_ISSUE, CONTRACTS, INVOICES, NAMES, NEEDED, OPTIONAL, RECEIPTS, heading
from tests.test_local_app import folder, found, gate, picks  # noqa: F401 - fixtures
from tests.xlsx_files import book, day

FRENCH = {
    "Marchés": [
        ["Réf. contrat", "Raison sociale", "Date d'échéance", "Montant du contrat", "Monnaie"],
        ["C1", "Garage", day(2026, 9, 1), 500000, "XAF"],
        ["C2", "Hôtel", day(2026, 9, 5), 300000, "XAF"],
    ],
    "Ventes": [
        [
            "Réf. facture",
            "Date de facture",
            "Nom du client",
            "Commande",
            "Total HT",
            "Taxes",
            "Total TTC",
            "Monnaie",
            "Date limite",
        ],
        ["F-001", day(2026, 9, 2), "Garage", "C1", 500000, 96250, 596250, "XAF", day(2026, 10, 2)],
    ],
    "Banque": [
        ["Date opération", "Motif", "Payeur", "Montant reçu", "Solde"],
        [day(2026, 10, 1), "VIR F-001", "Garage", 200000, 900000],
    ],
}
ENGLISH = {
    "Deals": [
        ["Contract ID", "Customer Name", "Due date", "Net amount", "Currency"],
        ["C1", "Garage", day(2026, 9, 1), 500, "EUR"],
    ],
    "Invoices": [
        ["Invoice number", "Invoice date", "Customer", "Contract", "Net amount", "VAT", "Currency", "Due date"],
        ["F-001", day(2026, 9, 2), "Garage", "C1", 500, 100, "EUR", day(2026, 10, 2)],
    ],
    "Payments": [
        ["Payment date", "Reference", "Customer", "Amount paid", "Currency", "Payment method"],
        [day(2026, 10, 1), "F-001", "Garage", 400, "EUR", "VIR"],
    ],
}
FCFA = {
    "contrats": [["N°", "Client", "Date", "Montant", "Devise"], ["C1", "Garage", day(2026, 9, 1), 500000, "FCFA"]],
    "factures": [
        ["N°", "Date", "Client", "Contrat", "Montant HT", "Devise"],
        ["F-001", day(2026, 9, 2), "Garage", "C1", 500000, "F CFA"],
    ],
    "paiements": [["Date", "Facture", "Client", "Montant"], [day(2026, 10, 1), "F-001", "Garage", 200000]],
}


def look(gate, folder, sheets):  # noqa: F811
    book(folder / "a.xlsx", sheets)
    gate.open_folder(str(folder))
    gate.look()
    return gate.view


def red(view):
    return {
        t["titre"]: [n["libelle"] for n in t["besoins"] if n["obligatoire"] and n["colonne"] not in t["choix"]]
        for t in view["tableaux"]
    }


@pytest.mark.parametrize(
    ("sheets", "expected"),
    [
        (
            FRENCH,
            {"underbilled.never_invoiced": (1, ["300 000 XAF"]), "remind.partly_paid": (1, ["396 250 XAF"])},
        ),
        (ENGLISH, {"remind.partly_paid": (1, ["200,00 EUR"])}),
    ],
)
def test_other_titles_need_one_click(gate, folder, sheets, expected):  # noqa: F811
    view = look(gate, folder, sheets)
    assert view["etape"] == "tableaux"  # proposed, never used before a person confirms
    assert red(view) == {"Contrats": [], "Factures": [], "Paiements": []}
    gate.confirm(picks(view))
    gate.look()
    assert found(gate.view) == expected


def test_the_currency_of_the_others_is_proposed(gate, folder):  # noqa: F811
    bank = look(gate, folder, FRENCH)["tableaux"][2]
    assert bank["choix"]["currency"] == "=XAF"
    assert "currency" in bank["proposes"]


def test_fcfa_is_asked_and_missing_columns_get_one_answer(gate, folder):  # noqa: F811
    view = look(gate, folder, FCFA)
    assert red(view) == {"Contrats": ["Devise"], "Factures": ["TVA", "Devise", "Échéance"], "Paiements": ["Devise"]}
    assert [t["fcfa"] for t in view["tableaux"]] == [True, True, False]
    given = picks(view)
    for role in given:
        given[role]["currency"] = "=XAF"
    given[INVOICES] |= {"tax": "=0", "due": f"={AFTER_ISSUE}30"}
    gate.confirm(given)
    gate.look()
    assert found(gate.view) == {"remind.partly_paid": (1, ["300 000 XAF"])}
    line = gate.view["causes"][0]["lignes"][0]
    assert ("Échéance", "02/10/2026, 59 jour(s) de retard") in [tuple(fact) for fact in line["faits"]]
    notes = " ".join(gate.view["notes"])
    assert "Devise : XAF, pour toutes les lignes, d'après votre choix" in notes
    assert "Échéance : 30 jour(s) après la facture, pour toutes les lignes" in notes


def test_an_answer_for_a_table_does_not_reach_another(gate, folder):  # noqa: F811
    look(gate, folder, FRENCH)
    gate.confirm(picks(gate.view))
    gate.look()
    assert gate.view["etape"] == "resultat"
    (folder / "a.xlsx").rename(folder / "b.xlsx")
    gate.look()
    gate.look()
    assert gate.view["etape"] == "tableaux"


@pytest.mark.parametrize("value", ["=CHF", "=", "=XAF; x"])
def test_only_the_answers_offered_are_taken(gate, folder, value):  # noqa: F811
    given = picks(look(gate, folder, FCFA))
    given[RECEIPTS]["currency"] = value
    with pytest.raises(RefusedError, match="réponse inconnue"):
        gate.confirm(given)
    with pytest.raises(RefusedError, match="réponse inconnue"):
        gate.confirm({RECEIPTS: {"amount": "=5"}})


@pytest.mark.parametrize(
    ("header", "cells"),
    [
        (["Total TTC"], ["119250"]),
        (["Montant"], ["119250"]),  # with or without tax: nobody knows
        (["Total"], ["119250"]),
        (["Total HT"], ["cent mille"]),
    ],
)
def test_an_invoice_amount_that_could_hold_tax_is_never_proposed(header, cells):
    assert "net" not in suggest(INVOICES, header, [cells], {})


@pytest.mark.parametrize(
    ("header", "cells", "column"),
    [
        (["Monnaie"], ["beaucoup"], "currency"),
        (["Date paiement"], ["hier"], "date"),
        (["Somme"], [""], "amount"),
        (["Payeur", "Nom"], ["A", "B"], "label"),
    ],
)
def test_a_title_without_the_right_cells_is_not_enough(header, cells, column):
    assert column not in suggest(RECEIPTS, header, [cells], {})


def test_two_columns_of_one_shape_are_left_to_the_person():
    samples = [["2026-01-01", "2026-01-02", "5", "6"]]
    assert suggest(RECEIPTS, ["a", "b", "c", "d"], samples, {}) == {}
    assert suggest(RECEIPTS, ["a", "b", "c", "Solde"], [["2026-01-01", "x", "5", "6"]], {}) == {"date": 0, "amount": 2}


def test_a_known_column_is_never_taken_again():
    header = ["Somme", "Montant"]
    assert suggest(RECEIPTS, header, [["5", "6"]], {"amount": 0}) == {}


def test_the_words_are_written_as_headings_and_fit_one_need():
    for role, columns in WORDS.items():
        assert columns.keys() <= {**NEEDED[role], **OPTIONAL[role]}.keys()
        for words in columns.values():
            assert [heading(word) for word in words.split()] == words.split()
            assert NAMES[role].keys().isdisjoint(words.split())
    assert WORDS.keys() == {CONTRACTS, INVOICES, RECEIPTS}


def test_a_lone_number_in_invoices_is_not_taken_for_an_amount_without_tax():
    known = {"tax": 1}
    assert suggest(INVOICES, ["Chiffre", "TVA"], [["119250", "19250"]], known) == {}


@pytest.mark.parametrize(("contracts", "invoices"), [("FCFA", "XAF"), ("XOF", "XAF")])
def test_a_doubt_on_the_currency_is_never_settled_by_the_others(gate, folder, contracts, invoices):  # noqa: F811
    sheets = {name: [list(row) for row in rows] for name, rows in FRENCH.items()}
    for row in sheets["Marchés"][1:]:
        row[4] = contracts
    sheets["Ventes"][1][7] = invoices
    bank = look(gate, folder, sheets)["tableaux"][2]
    assert "currency" not in bank["choix"]


def test_a_new_answer_gives_a_new_result(gate, folder):  # noqa: F811
    given = picks(look(gate, folder, FCFA))
    for role in given:
        given[role]["currency"] = "=XAF"
    given[INVOICES] |= {"tax": "=0", "due": f"={AFTER_ISSUE}30"}
    gate.confirm(given)
    gate.look()
    assert found(gate.view) != {}
    given[INVOICES]["due"] = f"={AFTER_ISSUE}90"
    gate.confirm(given)
    gate.look()
    assert found(gate.view) == {}  # not due yet
