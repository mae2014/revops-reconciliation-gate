"""Three hand-kept tables: docs/onboarding-ledgers.md, rule by rule."""

import csv
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from onboarding import ledgers, tables
from onboarding.__main__ import main
from onboarding.convert import UnreadableError
from rrg_workspace import records as tidy
from rrg_workspace.billing import FINDINGS, review
from rrg_workspace.cash import review_cash
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money

SCENARIO = Path(__file__).resolve().parents[1] / "scenarios" / "douala"
ZERO = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
CUTOFF = date(2026, 11, 30)

CONTRACT = {
    "N° contrat": "K1",
    "Client": "Garage Élan",
    "Facturable": "à la livraison",
    "Échéance ou livraison": "15/09/2026",
    "Preuve": "BL-1",
    "Montant HT": "1000",
    "Devise": "XAF",
    "Note": "",
}
INVOICE = {
    "N° facture": "FAC-1",
    "Date": "16/09/2026",
    "Client": "Garage Élan",
    "N° contrat": "K1",
    "HT": "1000",
    "TVA": "0",
    "Devise": "XAF",
    "Échéance": "16/10/2026",
    "Observation": "",
}
RECEIPT = {
    "Date": "20/09/2026",
    "Libellé": "VIR FAC-1",
    "Client": "Garage Élan",
    "Crédit": "1000",
    "Devise": "XAF",
    "Mode": "VIR",
    "Statut": "",
}


def write(folder, name, base, rows, mark=";"):
    rows = [{**base, **row} for row in rows]
    columns = list(dict.fromkeys(c for row in rows for c in row))
    with (folder / name).open("w", encoding="utf-8", newline="") as handle:
        out = csv.DictWriter(handle, columns, delimiter=mark, restval="")
        out.writeheader()
        out.writerows(rows)


@pytest.fixture
def look(tmp_path):
    def run(contracts=({},), invoices=({},), receipts=({},), *, order=None, delay=5):
        write(tmp_path, "contrats.csv", CONTRACT, contracts)
        write(tmp_path, "factures.csv", INVOICE, invoices, ",")
        write(tmp_path, "paiements.csv", RECEIPT, receipts, "\t")
        return ledgers.read(tmp_path, CUTOFF, order, delay)

    return run


def answers(records):
    """(kind, amount) by obligation and invoice, and the unmatched money by line."""
    billing = review(records.books, CUTOFF, ZERO)
    cash = review_cash(records.cash, records.books, billing, CUTOFF, ZERO, suspended=records.suspended)
    found = {}
    for decision in billing:
        for f in decision.findings:
            if f.kind in FINDINGS:
                found[f.kind, f.obligation_id] = f.amount.to_wire()["amount"] if f.amount else None
    for d in cash.invoices:
        if d.kind in ("remind", "hold", "credit_balance"):
            found[d.kind, d.invoice_id] = d.remaining.to_wire()["amount"]
    for p in cash.payments:
        if not p.matched:
            found[p.reason, p.payment_id] = p.left.to_wire()["amount"]
    return found


def wrong(out):
    """The places to correct. With one customer, nothing is left to control, or nobody may be reminded."""
    if any(p.file != "paiements.csv" for p in out.problems):
        assert out.records is None
    else:
        assert out.aside
        assert not any(kind == "remind" for kind, _ in answers(out.records))
    return [(p.file, p.line, p.column) for p in out.problems]


# ---- The fictional company ------------------------------------------------------------------------------


def test_the_untidy_tables_give_the_same_answers_as_the_tidy_records():
    out = ledgers.read(SCENARIO / "exports", CUTOFF, None, 5)
    clean, messy = tidy.load(SCENARIO / "records"), out.records
    dues = {o.key: t.key for o, t in zip(sorted_dues(messy), sorted_dues(clean), strict=True)}
    lines = {f"paiements.csv ligne {i}": p.key for i, p in enumerate(clean.cash.payments, start=2)}
    renamed = {(kind, lines.get(key, dues.get(key, key))): v for (kind, key), v in answers(messy).items()}
    assert renamed == answers(clean)
    assert len(renamed) == 22
    assert [
        (s.place, [(i, a.to_wire()["amount"]) for i, a in s.parts], s.left.to_wire()["amount"]) for s in out.splits
    ] == [("paiements.csv ligne 35", [("FAC-036", "1431000"), ("FAC-037", "954000")], "115000")]


def sorted_dues(records):
    return sorted(
        records.books.obligations,
        key=lambda o: (records.customers[o.customer_id][:6].casefold(), o.trigger_date, o.price.amount),
    )


# ---- Cells ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "code", "expected"),
    [
        ("400.000", "XAF", "400000"),
        ("400,000", "XOF", "400000"),
        ("4.800.000", "XAF", "4800000"),
        ("4 800 000", "XAF", "4800000"),
        ("4800000,00", "XAF", "4800000"),
        ("0", "XAF", "0"),
        ("007", "XAF", "7"),
        ("1.250.000,50", "KES", "1250000.50"),
        ("92 000,00", "EUR", "92000.00"),
        ("-77.000", "XAF", "-77000"),
    ],
)
def test_amounts(raw, code, expected):
    assert ledgers.money(raw, code).to_wire()["amount"] == expected


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("400.000", "EUR"),
        ("1,234", "KES"),
        ("999,50", "XAF"),
        ("4.80.000", "XAF"),
        ("4.800,000", "XAF"),
        ("dix", "XAF"),
    ],
)
def test_amounts_with_two_readings_or_none_are_refused(raw, code):
    with pytest.raises(UnreadableError):
        ledgers.money(raw, code)


def test_currencies():
    assert [ledgers.currency(c) for c in (" xaf ", "€", "Euros", "KES")] == ["XAF", "EUR", "EUR", "KES"]
    for bad, why in (("FCFA", "deux monnaies"), ("F CFA", "deux monnaies"), ("BTC", "non reconnue")):
        with pytest.raises(UnreadableError, match=why):
            ledgers.currency(bad)


def test_day_and_month_are_never_guessed(look):
    twelve = {"Échéance ou livraison": "03/04/2026"}
    assert wrong(look([twelve])) == [("contrats.csv", 2, "Échéance ou livraison")]
    due = look([twelve], order="jma").records.books.obligations[0]
    assert due.trigger_date == date(2026, 4, 3)
    assert wrong(look([{"Échéance ou livraison": "31/09/2026"}])) == [("contrats.csv", 2, "Échéance ou livraison")]


# ---- Contracts -----------------------------------------------------------------------------------------


def test_the_same_customer_whatever_the_accents_and_spaces(look):
    out = look(invoices=[{"Client": "GARAGE  ELAN "}], receipts=[{"Client": "garage-élan"}])
    assert answers(out.records) == {}
    assert out.records.customers == {"CLI-001": "Garage Élan"}


def test_another_spelling_is_another_customer_and_suspends_the_reminder(look):
    found = answers(look(receipts=[{"Client": "Garage Elen"}]).records)
    assert found == {("hold", "FAC-1"): "1000", ("other_company", "paiements.csv ligne 2"): "1000"}


def test_what_makes_an_amount_billable_is_asked(look):
    assert wrong(look([{"Facturable": ""}])) == [("contrats.csv", 2, "Facturable")]
    assert wrong(look([{"Facturable": "bientôt"}])) == [("contrats.csv", 2, "Facturable")]
    for word, trigger in (("À l\u2019étape", "milestone"), ("a date", "schedule"), ("Livraison", "delivery")):
        assert look([{"Facturable": word}]).records.books.obligations[0].trigger == trigger
    assert answers(look([{"Preuve": ""}]).records) == {("to_review", "K1 du 15/09/2026"): None}


def test_the_delay_to_invoice_is_the_one_given(look):
    assert look(delay=0).records.books.obligations[0].invoice_by == date(2026, 9, 15)
    out = look()
    assert out.records.books.obligations[0].invoice_by == date(2026, 9, 20)
    assert any("délai pour facturer : 5 jour(s)" in n for n in out.notes)


def test_price_notes(look):
    price = {"HT": "800"}, {"Crédit": "800"}
    ok = look([{"Note": "Nouveau prix 800 (OK direction)"}], [price[0]], [price[1]])
    assert answers(ok.records) == {}
    assert any("date d'accord" in n for n in ok.notes)
    for state in ("à valider", "en attente"):
        waiting = look([{"Note": f"nouveau prix 800 ({state})"}], [price[0]], [price[1]])
        assert answers(waiting.records) == {("to_justify", "K1 du 15/09/2026"): "200"}
    for note in ("nouveau prix 800", "nouveau prix 800 (peut-être)", "nouveau prix 8,5 (OK)", "remise de 10 %"):
        assert wrong(look([{"Note": note}])) == [("contrats.csv", 2, "Note")]
    assert any("contrats.csv : note(s) non lue(s)" in n for n in look([{"Note": "client fidèle"}]).notes)


def test_pasted_and_contradictory_contract_lines(look):
    out = look([{}, {}])
    assert len(out.records.books.obligations) == 1
    assert "contrats.csv : ligne 3 identique à la ligne 2" in out.notes
    two = look([{}, {"Montant HT": "500", "Preuve": "BL-2"}], [{"Période": "15/09/2026"}])
    assert wrong(two) == [("factures.csv", 2, "Période")]  # two amounts on that day
    assert wrong(look([{}, {"Client": "Autre", "Preuve": "BL-2"}])) == [("contrats.csv", 3, "Client")]
    assert wrong(look([{"Montant HT": "-5"}])) == [("contrats.csv", 2, "")]


# ---- Invoices ------------------------------------------------------------------------------------------

QUARTERS = [
    {"Facturable": "à date", "Preuve": "", "Échéance ou livraison": d}
    for d in ("01/01/2026", "01/04/2026", "13/07/2026")
]


def test_an_invoice_goes_to_the_latest_amount_before_it(look):
    bills = [{"N° facture": "FAC-1", "Date": "02/01/2026"}, {"N° facture": "FAC-2", "Date": "14/07/2026"}]
    out = look(QUARTERS, bills)
    assert [line.obligation_id for line in out.records.books.lines] == ["K1 du 01/01/2026", "K1 du 13/07/2026"]
    assert answers(out.records)["underbilled", "K1 du 01/04/2026"] == "1000"
    assert any(n.startswith("2 facture(s) rattachée(s)") for n in out.notes)
    same_day = look(QUARTERS, [{"Date": "01/04/2026"}])
    assert same_day.records.books.lines[0].obligation_id == "K1 du 01/04/2026"
    early = look(QUARTERS, [{"Date": "20/12/2025"}])
    assert early.records.books.lines[0].obligation_id == "K1 du 01/01/2026"


def test_two_invoices_on_one_amount_with_an_earlier_one_empty_need_a_period(look):
    bills = [{"N° facture": "FAC-1", "Date": "14/07/2026"}, {"N° facture": "FAC-2", "Date": "15/07/2026"}]
    assert wrong(look(QUARTERS, bills)) == [("factures.csv", 2, "Période"), ("factures.csv", 3, "Période")]
    bills[0]["Période"], bills[1]["Période"] = "01/04/2026", "13/07/2026"
    out = look(QUARTERS, bills)
    assert [line.obligation_id for line in out.records.books.lines] == ["K1 du 01/04/2026", "K1 du 13/07/2026"]
    bills[1]["Période"] = "02/07/2026"
    assert wrong(look(QUARTERS, bills)) == [("factures.csv", 3, "Période")]
    void = [{"Date": "14/07/2026", "Observation": "annulée"}, {"N° facture": "FAC-2", "Date": "15/07/2026"}]
    assert look(QUARTERS, void).records is not None


def test_invoice_numbers(look):
    out = look(invoices=[{}, {}])
    assert len(out.records.books.lines) == 1
    assert "factures.csv : ligne 3 identique à la ligne 2" in out.notes
    parts = look(invoices=[{"HT": "600"}, {"HT": "400"}])
    assert answers(parts.records) == {}
    assert len(parts.records.cash.invoices) == 1
    for other in ({"Date": "17/09/2026"}, {"Échéance": "17/10/2026"}, {"Client": "X"}, {"Observation": "annulée"}):
        assert wrong(look(invoices=[{}, other])) == [("factures.csv", 3, "N° facture")]
    assert wrong(look(invoices=[{"N° contrat": "K9"}])) == [("factures.csv", 2, "N° contrat")]


def test_a_void_invoice_and_its_replacement(look):
    bills = [{"Observation": "ANNULÉE"}, {"N° facture": "FAC-2", "Observation": "remplace FAC-1"}]
    out = look(invoices=bills)
    assert answers(out.records) == {
        ("hold", "FAC-2"): "1000",
        ("invoice_not_valid", "paiements.csv ligne 2"): "1000",
    }
    assert not any("non lue" in n for n in out.notes)


def test_credit_notes(look):
    note = {
        "N° facture": "AV-1",
        "HT": "-200",
        "Échéance": "",
        "N° contrat": "",
        "Observation": "avoir sur FAC-1 : retour",
    }
    out = look(invoices=[{}, note], receipts=[{"Crédit": "800"}])
    assert answers(out.records) == {("to_justify", "K1 du 15/09/2026"): "200"}
    assert answers(look(invoices=[note, {}], receipts=[{"Crédit": "800"}]).records)  # whatever the order
    assert len(look(invoices=[{}, note, note]).records.books.credits) == 1
    for bad, column in (
        ({"Observation": "geste"}, "Observation"),
        ({"Observation": "avoir sur FAC-9"}, "Observation"),
        ({"Client": "Autre"}, "Client"),
        ({"HT": "200"}, "HT"),
        ({"N° facture": "FAC-1"}, "N° facture"),
    ):
        assert wrong(look(invoices=[{}, {**note, **bad}])) == [("factures.csv", 3, column)]
    split = [{"HT": "600"}, {"HT": "400"}, note]
    assert wrong(look(invoices=split)) == [("factures.csv", 4, "Observation")]


def test_a_note_about_money_is_never_ignored(look):
    for note in ("à annuler ?", "voir avoir", "remise 5 %"):
        assert wrong(look(invoices=[{"Observation": note}])) == [("factures.csv", 2, "Observation")]
    out = look(invoices=[{"Observation": "envoyée par mail"}])
    assert "factures.csv : note(s) non lue(s), à relire vous-même, ligne(s) 2" in out.notes


# ---- Receipts ------------------------------------------------------------------------------------------

TWO = ([{}, {"N° contrat": "K2", "Preuve": "BL-2"}], [{}, {"N° facture": "FAC-2", "N° contrat": "K2"}])
BOTH = {"Libellé": "VIR FAC-1/fac-2"}


def test_one_receipt_for_two_invoices_is_proposed_when_it_covers_both(look):
    out = look(*TWO, [{**BOTH, "Crédit": "2100"}])
    assert answers(out.records) == {("remainder", "paiements.csv ligne 2"): "100"}
    assert [(i, a.to_wire()["amount"]) for i, a in out.splits[0].parts] == [("FAC-1", "1000"), ("FAC-2", "1000")]
    assert not look(*TWO, [{**BOTH, "Crédit": "2000"}]).splits[0].left.amount


def test_one_franc_short_splits_nothing(look):
    out = look(*TWO, [{**BOTH, "Crédit": "1999"}])
    assert not out.splits
    assert answers(out.records) == {
        ("hold", "FAC-1"): "1000",
        ("hold", "FAC-2"): "1000",
        ("no_invoice", "paiements.csv ligne 2"): "1999",
    }
    assert "Demander la répartition" in out.records.remarks["paiements.csv ligne 2"]


def test_what_was_already_paid_is_not_paid_again(look):
    receipts = [{**BOTH, "Crédit": "1400", "Date": "25/09/2026"}, {"Crédit": "600"}]
    out = look(*TWO, receipts)  # the older receipt is read first, whatever the line order
    assert answers(out.records) == {}
    assert [a.to_wire()["amount"] for _, a in out.splits[0].parts] == ["400", "1000"]
    double = look(receipts=[{}, {"Date": "21/09/2026"}])
    assert answers(double.records) == {("no_invoice", "paiements.csv ligne 3"): "1000"}
    assert "déjà réglée" in double.records.remarks["paiements.csv ligne 3"]


def test_a_credit_note_lowers_what_a_receipt_can_pay(look):
    note = {"N° facture": "AV-1", "HT": "-200", "Observation": "avoir sur FAC-1"}
    found = answers(look(invoices=[{}, note]).records)
    assert found == {("to_justify", "K1 du 15/09/2026"): "200", ("remainder", "paiements.csv ligne 2"): "200"}
    assert answers(look(invoices=[{}, {**note, "Date": "15/12/2026"}]).records) == {}


def test_a_withholding_already_covers_its_part(look):
    held = {"Crédit": "950", "Retenue à la source": "50", "Attestation reçue le": "28/09/2026"}
    out = look(receipts=[held, {"Crédit": "50", "Date": "25/09/2026"}])
    assert answers(out.records) == {("no_invoice", "paiements.csv ligne 3"): "50"}


def test_the_customer_can_still_pay_after_another_company_did(look):
    out = look(receipts=[{"Client": "Groupe"}, {"Date": "21/09/2026"}])
    assert answers(out.records) == {("other_company", "paiements.csv ligne 2"): "1000"}


def test_an_overpaid_invoice_keeps_the_rest_apart(look):
    assert answers(look(receipts=[{"Crédit": "1200"}]).records) == {("remainder", "paiements.csv ligne 2"): "200"}
    assert answers(look(receipts=[{"Crédit": "700"}]).records) == {("remind", "FAC-1"): "300"}


def test_only_a_number_written_in_the_label_links_a_receipt(look):
    for label in ("VIREMENT", "FAC-11", "FAC-1-2", "XFAC-1", "A-FAC-1"):
        found = answers(look(receipts=[{"Libellé": label}]).records)
        assert found == {("hold", "FAC-1"): "1000", ("no_invoice", "paiements.csv ligne 2"): "1000"}
    short = look(invoices=[{"N° facture": "12"}], receipts=[{"Libellé": "VIR 12"}])
    assert ("no_invoice", "paiements.csv ligne 2") in answers(short.records)
    long = look(invoices=[{"N° facture": "2026"}], receipts=[{"Libellé": "VIR 2026"}])
    assert answers(long.records) == {}


def test_receipts_on_a_void_or_foreign_invoice_among_several_are_not_split(look):
    contracts, invoices = TWO
    out = look(contracts, [{"Observation": "annulée"}, invoices[1]], [{**BOTH, "Crédit": "5000"}])
    assert not out.splits
    assert "annulée ou dans une autre monnaie" in out.records.remarks["paiements.csv ligne 2"]
    euro = look(receipts=[{"Devise": "EUR", "Crédit": "1000,00"}])
    assert ("other_currency", "paiements.csv ligne 2") in answers(euro.records)


def test_pending_and_returned_receipts(look):
    assert answers(look(receipts=[{"Statut": "en cours"}]).records) == {("hold", "FAC-1"): "1000"}
    assert answers(look(receipts=[{"Statut": "Rejeté"}]).records) == {("remind", "FAC-1"): "1000"}
    then = look(receipts=[{"Statut": "Rejeté"}, {"Date": "21/09/2026"}])
    assert answers(then.records) == {}  # the returned one used nothing
    assert wrong(look(receipts=[{"Statut": "bof"}])) == [("paiements.csv", 2, "Statut")]


def test_a_receipt_after_the_cutoff_settles_nothing(look):
    late = look(receipts=[{"Date": "15/12/2026"}, {}])
    assert answers(late.records) == {}
    assert answers(look(receipts=[{"Date": "15/12/2026"}]).records) == {("remind", "FAC-1"): "1000"}


def test_mobile_money_needs_its_fee(look):
    mobile = {"Mode": "Mobile Money", "Crédit": "990"}
    assert wrong(look(receipts=[mobile])) == [("paiements.csv", 2, "Frais")]
    assert answers(look(receipts=[{**mobile, "Frais": "10"}]).records) == {}
    assert answers(look(receipts=[{**mobile, "Crédit": "1000", "Frais": "0"}]).records) == {}


def test_withholding(look):
    held = {"Crédit": "950", "Retenue à la source": "50"}
    assert answers(look(receipts=[held]).records) == {("hold", "FAC-1"): "50"}
    assert answers(look(receipts=[{**held, "Attestation reçue le": "28/09/2026"}]).records) == {}
    assert wrong(look(receipts=[{**held, "Libellé": "VIR"}])) == [("paiements.csv", 2, "Retenue à la source")]
    lone = {"Attestation reçue le": "28/09/2026"}
    assert wrong(look(receipts=[lone])) == [("paiements.csv", 2, "Retenue à la source")]
    assert any("aucune colonne Retenue" in n for n in look().notes)
    assert not any("aucune colonne Retenue" in n for n in look(receipts=[held]).notes)


def test_an_empty_needed_cell_and_a_missing_status_column(look, tmp_path):
    assert wrong(look(receipts=[{"Client": " "}])) == [("paiements.csv", 2, "Client")]
    look()
    path = tmp_path / "paiements.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("Statut", "Humeur"), encoding="utf-8")
    out = ledgers.read(tmp_path, CUTOFF, None, 5)
    assert "aucune colonne Statut : chaque paiement est supposé reçu" in out.notes
    assert answers(out.records) == {}


def test_a_contract_in_error_adds_no_message_on_its_invoices(look):
    assert wrong(look([{"Devise": "FCFA"}])) == [("contrats.csv", 2, "Devise")]


def test_blank_negative_and_twin_receipts(look):
    out = look(receipts=[{}, {"Crédit": "", "Libellé": "FRAIS BANCAIRES"}])
    assert "paiements.csv : 1 ligne(s) sans montant reçu, ignorée(s)" in out.notes
    assert wrong(look(receipts=[{"Crédit": "-5"}])) == [("paiements.csv", 2, "Crédit")]
    twins = look(receipts=[{"Libellé": "VIR"}, {"Libellé": "VIR"}])
    assert len(twins.records.cash.payments) == 2  # both kept: a customer can pay twice
    assert "paiements.csv : ligne 3 identique à la ligne 2" in twins.notes


# ---- Files and command ---------------------------------------------------------------------------------


def test_files_of_the_wrong_shape(look, tmp_path, monkeypatch):
    look()
    contracts = tmp_path / "contrats.csv"
    good = contracts.read_text(encoding="utf-8")

    def refusal(text):
        contracts.write_bytes(text if isinstance(text, bytes) else text.encode())
        (problem,) = ledgers.read(tmp_path, CUTOFF, None, 5).problems
        assert problem.file == "contrats.csv"
        return problem.text

    assert "manquante(s) : Client" in refusal(good.replace("Client", "Qui"))
    assert "même information" in refusal(good.replace("Preuve", "Client"))
    assert "aucune ligne" in refusal(good.splitlines()[0] + "\n;;;;;;;\n")
    assert "cases au lieu de" in refusal(good + "a;b\n")
    assert "mal formé" in refusal(good + '"' + "x" * 200_000)
    assert "Excel renommé" in refusal(b"PK\x03\x04")
    monkeypatch.setattr(tables, "MAX_DATA_ROWS", 1)
    assert "trop de lignes" in refusal(good + good.splitlines()[1] + "\n")
    monkeypatch.setattr(tables, "MAX_FILE_BYTES", 3)
    problems = ledgers.read(tmp_path, CUTOFF, None, 5).problems
    assert {p.text for p in problems} == {"fichier trop gros (50 Mo au maximum)"}
    for name in tables.NEEDED:
        (tmp_path / name).unlink()
    (tmp_path / "factures.xlsx").touch()
    (tmp_path / "paiements.csv").symlink_to(contracts)
    problems = ledgers.read(tmp_path, CUTOFF, None, 5).problems
    assert [p.file for p in problems] == ["contrats", "factures.xlsx", "paiements.csv"]
    assert "tableau introuvable" in problems[0].text
    assert "classeur abîmé" in problems[1].text
    assert "pas un raccourci" in problems[2].text


def test_a_windows_export_is_read_and_announced(look, tmp_path):
    look()
    path = tmp_path / "contrats.csv"
    path.write_bytes(path.read_text(encoding="utf-8").encode("cp1252"))
    out = ledgers.read(tmp_path, CUTOFF, None, 5)
    assert answers(out.records) == {}
    assert any("encodage Windows" in n for n in out.notes)


def test_control_characters_never_reach_the_screen(look):
    for column in ("Client", "N° contrat"):
        assert wrong(look([{column: "a\x1b[31mb"}]))[0] == ("contrats.csv", 2, column)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Path(shutil.copytree(SCENARIO / "exports", tmp_path / "mes-tableaux"))


def test_the_command_says_what_it_assumed_then_the_result(folder, capsys):
    before = {p: p.read_bytes() for p in folder.iterdir()}
    assert main(["carnets", "mes-tableaux", "--date", "30/11/2026"]) == 0
    out = capsys.readouterr().out
    assert out.index("supposé") < out.index("À CONFIRMER : 1") < out.index("1. FACTURATION") < out.index("2. PAIEMENTS")
    assert "1 431 000 XAF sur FAC-036 + 954 000 XAF sur FAC-037. Reste 115 000 XAF." in out
    assert "NE PAS relancer pour l'instant : 6 (6 401 000 XAF)" in out
    assert {p: p.read_bytes() for p in folder.iterdir()} == before
    assert sorted(p.name for p in folder.parent.iterdir()) == ["mes-tableaux"]


def test_a_remark_replaces_the_general_sentence(folder, capsys):
    path = folder / "paiements.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("2 500 000", "2 000 000"), encoding="utf-8")
    assert main(["carnets", "mes-tableaux", "--date", "2026-11-30"]) == 0
    out = capsys.readouterr().out
    assert "la somme ne les couvre pas. Demander la répartition." in out
    assert "À CONFIRMER" not in out


def test_a_refusal_gives_the_place_and_never_the_value(folder, capsys):
    path = folder / "factures.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("77 000", "SECRET", 1), encoding="utf-8")
    assert main(["carnets", "mes-tableaux", "--date", "2026-11-30"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"factures\.csv \[TVA\], ligne\(s\) 2 : nombre illisible", out)
    assert "SECRET" not in out
    assert "La liste complète" not in out
    path.write_text(
        path.read_text(encoding="utf-8").replace("GARAGE BONALOKA (FICTIF);CTR-001", ";", 1), encoding="utf-8"
    )
    assert main(["carnets", "mes-tableaux", "--date", "2026-11-30"]) == 1
    assert "ne mène à aucun client" in capsys.readouterr().out


def test_wrong_commands(folder, capsys):
    for extra in (["--delai", "-1"], ["--delai", "x"], ["--sortie", "output/x"]):
        assert main(["carnets", "mes-tableaux", "--date", "2026-11-30", *extra]) == 2
    (folder / "f.txt").touch()
    assert main(["carnets", "mes-tableaux/f.txt", "--date", "2026-11-30"]) == 2
    assert main(["carnets", "../ailleurs", "--date", "2026-11-30"]) == 2
    assert main(["carnets", "mes-tableaux", "--date", "2026-11-30", "--delai", "0"]) == 0
    assert "SECRET" not in capsys.readouterr().out
