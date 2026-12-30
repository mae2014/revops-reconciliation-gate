"""Wrong lines are set aside without a false statement: docs/onboarding-ledgers.md, "Lines set aside"."""

import csv
import io
import shutil

import pytest

from onboarding import ledgers
from onboarding.__main__ import main
from tests.test_ledgers import CUTOFF, SCENARIO, answers, look  # noqa: F401 (fixture)

EXPORTS = SCENARIO / "exports"
CLAIMS = {"remind", "underbilled", "to_justify", "overbilled", "credit_balance"}
OTHER = {"Client": "Hôtel Océan", "N° contrat": "K2", "Preuve": "BL-2"}
BILL = {"Client": "Hôtel Océan", "N° contrat": "K2", "N° facture": "FAC-2"}
UNPAID = [{"Libellé": "VIR", "Crédit": ""}]
LATE = {("remind", "FAC-1"): "1000", ("remind", "FAC-2"): "1000"}


def places(out):
    return [(p.file, p.line, p.column) for p in out.problems]


def test_a_right_folder_says_nothing_about_lines_set_aside(look):  # noqa: F811
    out = look([{}, OTHER], [{}, BILL], UNPAID)
    assert out.aside is None
    assert answers(out.records) == LATE


@pytest.mark.parametrize(
    ("contract", "bill", "place"),
    [
        ({"Devise": "FCFA"}, {}, ("contrats.csv", 3, "Devise")),
        ({}, {"HT": "mille"}, ("factures.csv", 3, "HT")),
        ({}, {"N° contrat": "K9"}, ("factures.csv", 3, "N° contrat")),
        ({}, {"Client": ""}, ("factures.csv", 3, "Client")),
        ({"Client": ""}, {}, ("contrats.csv", 3, "Client")),
        ({}, {"Observation": "avoir"}, ("factures.csv", 3, "Observation")),
    ],
)
def test_a_wrong_line_takes_its_customer_out_and_keeps_the_others(look, contract, bill, place):  # noqa: F811
    out = look([{}, {**OTHER, **contract}], [{}, {**BILL, **bill}], UNPAID)
    assert places(out) == [place]
    assert out.aside.out == ["Hôtel Océan"]
    assert answers(out.records) == {("remind", "FAC-1"): "1000"}
    assert out.aside.used["contrats.csv"] == (1, 2)


def test_what_is_left_out_is_counted(look):  # noqa: F811
    lines = [{}, OTHER, OTHER, {**OTHER, "Preuve": "BL-3", "Montant HT": "2 500"}, {**OTHER, "Montant HT": "beaucoup"}]
    out = look(lines, [{}], UNPAID)
    assert [m.to_wire()["amount"] for m in out.aside.amounts] == ["1000", "2500"]  # the pasted line counts once
    assert out.aside.unpriced == 1


def test_customers_sharing_a_number_go_out_together(look):  # noqa: F811
    third = {"Client": "Tiers", "N° contrat": "K3", "Preuve": "BL-3"}
    bills = [{**BILL, "HT": "mille"}, {**BILL, "Client": "Tiers", "N° facture": "FAC-3"}]  # Tiers billed on K2
    out = look([{}, OTHER, third], [{}, *bills], UNPAID)
    assert out.aside.out == ["Hôtel Océan", "Tiers"]
    assert places(out) == [("factures.csv", 3, "HT")]


def test_the_customers_of_a_chain_of_shared_numbers_all_go_out(look):  # noqa: F811
    """Each was billed on the contract of the one before: with Océan out, none of them can be controlled."""
    others = [
        {"Client": name, "N° contrat": number, "Preuve": f"BL-{number}"}
        for name, number in (("Tiers", "K3"), ("Quart", "K4"), ("Cinq", "K5"))
    ]
    bills = [
        {**BILL, "HT": "mille"},
        {"Client": "Cinq", "N° contrat": "K4", "N° facture": "FAC-5"},
        {"Client": "Quart", "N° contrat": "K3", "N° facture": "FAC-4"},
        {"Client": "Tiers", "N° contrat": "K2", "N° facture": "FAC-3"},
    ]
    out = look([{}, OTHER, *others], [{}, *bills], UNPAID)
    assert out.aside.out == ["Cinq", "Hôtel Océan", "Quart", "Tiers"]
    assert places(out) == [("factures.csv", 3, "HT")]  # and no false message on the right lines
    assert answers(out.records) == {("remind", "FAC-1"): "1000"}


def test_one_invoice_number_with_two_customers_takes_both_out(look):  # noqa: F811
    out = look([{}, OTHER], [{}, {**BILL, "N° facture": "FAC-1"}], UNPAID)
    assert out.records is None
    third = {"Client": "Tiers", "N° contrat": "K3", "Preuve": "BL-3"}
    out = look([{}, OTHER, third], [{}, {**BILL, "N° facture": "FAC-1"}], UNPAID)
    assert out.aside.out == ["Garage Élan", "Hôtel Océan"]


def test_an_unreadable_name_leads_to_nobody_and_is_never_shown(look):  # noqa: F811
    out = look([{}, OTHER], [{}, BILL], [{"Client": "Garage\x1b[31m", "Libellé": "VIR"}])
    assert out.aside.everyone
    out = look([{}, {**OTHER, "Client": "Mal\x1b[31m"}], [{}, BILL], UNPAID)
    assert out.aside.out == ["Hôtel Océan"]


def test_a_wrong_receipt_suspends_the_reminders_it_touches_and_nothing_else(look):  # noqa: F811
    contracts = [{}, {**OTHER, "Montant HT": "1500"}]
    base = {("underbilled", "K2 du 15/09/2026"): "500"}
    for receipt, suspended in (
        ({"Date": "hier", "Libellé": "VIR"}, ["Garage Élan"]),
        ({"Date": "hier", "Libellé": "VIR FAC-2"}, ["Garage Élan", "Hôtel Océan"]),
        ({"Client": "", "Libellé": "VIR FAC-2"}, ["Hôtel Océan"]),
    ):
        out = look(contracts, [{}, BILL], [receipt])
        assert (out.aside.out, out.aside.suspended, out.aside.everyone) == ([], suspended, False)
        assert out.aside.used["paiements.csv"] == (0, 1)
        kinds = {"FAC-1": "Garage Élan", "FAC-2": "Hôtel Océan"}
        expected = {("hold" if who in suspended else "remind", key): "1000" for key, who in kinds.items()}
        assert answers(out.records) == {**base, **expected}


@pytest.mark.parametrize("client", ["", "Garaje Elan"])
def test_a_wrong_receipt_from_nobody_known_suspends_every_reminder(look, client):  # noqa: F811
    out = look([{}, OTHER], [{}, BILL], [{"Client": client, "Libellé": "VIR", "Date": "hier"}])
    assert out.aside.everyone
    assert answers(out.records) == {("hold", "FAC-1"): "1000", ("hold", "FAC-2"): "1000"}


def test_a_receipt_shared_with_a_customer_taken_out_suspends_the_other(look):  # noqa: F811
    bad = {**BILL, "HT": "mille"}
    for receipt in ({"Client": "Hôtel Océan"}, {"Libellé": "VIR FAC-1 FAC-2"}, {"Libellé": "VIR FAC-2"}):
        out = look([{}, OTHER], [{}, bad], [receipt])
        assert out.aside.suspended == ["Garage Élan"]
        assert answers(out.records) == {("hold", "FAC-1"): "1000"}
        assert out.aside.used["paiements.csv"] == (0, 1)


def test_an_invoice_that_leads_to_nobody_stops_everything(look):  # noqa: F811
    out = look([{}, OTHER], [{}, {**BILL, "Client": "", "N° contrat": "K9"}])
    assert out.records is None
    assert "aucun client" in out.stop


def test_mistakes_found_at_different_steps_are_all_reported(look):  # noqa: F811
    third = {"Client": "Tiers", "N° contrat": "K3", "Preuve": "BL-3"}
    bills = [{}, {"Client": "Tiers", "N° contrat": "K3", "N° facture": "FAC-3", "TVA": "?"}]
    out = look([{}, {**OTHER, "Devise": "FCFA"}, third], bills, [{"Date": "hier"}])
    assert places(out) == [("contrats.csv", 3, "Devise"), ("factures.csv", 3, "TVA"), ("paiements.csv", 2, "Date")]
    assert out.aside.out == ["Hôtel Océan", "Tiers"]


def test_a_customer_without_contract_is_named_as_unknown(look):  # noqa: F811
    out = look([{}], [{}, BILL])
    assert (out.aside.out, out.aside.unknown) == (["Hôtel Océan"], ["Hôtel Océan"])


def corrupted(text):
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    for i, row in enumerate(rows[1:], start=1):
        for j, cell in enumerate(row):
            bad = ("", "?!")[(i + j) % 2]
            if bad == cell:
                bad = "\x07"
            out = io.StringIO()
            changed = [*rows[:i], [*row[:j], bad, *row[j + 1 :]], *rows[i + 1 :]]
            csv.writer(out, delimiter=";", lineterminator="\n").writerows(changed)
            yield out.getvalue()


@pytest.mark.parametrize("name", ["contrats.csv", "factures.csv", "paiements.csv"])
def test_a_partial_control_says_less_and_never_something_else(tmp_path, name):
    """Every cell of every line of the fictional company, corrupted in turn."""
    folder = shutil.copytree(EXPORTS, tmp_path / "t")
    truth = answers(ledgers.read(folder, CUTOFF, "jma", 5).records)
    text, partial = (folder / name).read_text(encoding="utf-8-sig"), 0
    for changed in corrupted(text):
        (folder / name).write_text(changed, encoding="utf-8")
        out = ledgers.read(folder, CUTOFF, "jma", 5)
        if out.aside is None:  # a cell nobody reads, a value that is right too, or no control at all
            continue
        partial += 1
        said = {key: value for key, value in answers(out.records).items() if key[0] in CLAIMS}
        assert said.items() <= truth.items()
    assert partial > 100


def test_the_command_starts_with_what_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    folder = shutil.copytree(EXPORTS, tmp_path / "t")

    def run(name, old, new):
        source = (EXPORTS / name).read_text(encoding="utf-8")
        assert old in source
        (folder / name).write_text(source.replace(old, new, 1), encoding="utf-8")
        assert main(["carnets", "t", "--date", "2026-11-30"]) == 0
        (folder / name).write_text(source, encoding="utf-8")
        return capsys.readouterr().out

    out = run("contrats.csv", ";400000;", ";SECRET;")
    assert out.startswith("CONTRÔLE PARTIEL : 1 point(s) à corriger.")
    assert "Clients sortis du contrôle, rien n'est dit sur eux : 1\n  Garage Bonaloka (fictif)\n" in out
    assert "et 1 ligne(s) sans montant lisible" in out
    assert "SECRET" not in out
    assert out.index("CONTRÔLE PARTIEL") < out.index("supposé") < out.index("1. FACTURATION")
    out = run("paiements.csv", ";477 000;", ";SECRET;")
    assert "Relances suspendues, paiement à corriger : GARAGE BONALOKA (FICTIF)" in out or "Garage Bonaloka" in out
    out = run("paiements.csv", "21/01/2026;FAC-001;Garage Bonaloka (fictif) ;477 000", "21/01/2026;VIR;;477 000")
    assert "suspendues pour TOUS les clients" in out
    assert "que vous pouvez relancer : 0" in out
    assert "Un paiement mis de côté peut venir de ce client." in out
    out = run("factures.csv", ";CTR-002;", ";CTR-999;").splitlines()
    assert any("[N° contrat]" in line for line in out)
