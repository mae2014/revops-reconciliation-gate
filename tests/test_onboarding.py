"""The onboarding step: a French client's exports, wrong files, and what it must never do."""

import csv
import json
import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from engine.report import build
from engine.rules import r2_contract_invoice_mismatch as r2
from engine.rules import r4_failed_payment_dunning as r4
from engine.rules import r5_invoice_cash_gap as r5
from engine.rules import r7_unapplied_cash as r7
from onboarding import convert, french
from onboarding.__main__ import FIX, KEY_TABLE, PAGE, REGISTER, REPORT, main
from onboarding.catalogue import DEFAULT_POLICY, SOURCES, WORDS
from onboarding.reading import MAX_FILE_BYTES
from tests.conftest import AS_OF, ROOT

SAMPLE = ROOT / "sample_data"
OUT = "output/mon-rapport"
NAMES = {s.contract: s.file for s in SOURCES}
STAGES = {"closed_won": "Gagnée", "closed_lost": "Perdue"}
STATUSES = {"paid": "Payée", "open": "Ouverte", "past_due": "En retard", "failed": "Échec", "void": "Annulée"}
PAID = {"settled": "Reçu", "pending": "En attente", "reversed": "Rejeté"}


@pytest.fixture(autouse=True)
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def french_date(iso):
    return "/".join(reversed(iso.split("-"))) if iso else ""


def french_amount(text):
    return f"{float(text):,.2f}".replace(",", "\u00a0").replace(".", ",") if text else ""


def deal_key(key):
    return f"HS-{99999 - int(key[2:])}/x"


def invoice_key(key):
    return f"FAC 2026-{key[4:]}" if key else ""


def write(name, rows, *, folder="client", mark=";", encoding="utf-8-sig"):
    path = Path(folder) / name
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding=encoding, newline="") as f:
        writer = csv.writer(f, delimiter=mark)
        writer.writerow(rows[0])
        writer.writerows(r.values() for r in rows)
    return path


def sample(name):
    with (SAMPLE / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def deal(**change):
    base = {
        "numero_affaire": "HS-1",
        "client": "Client A",
        "etape": "gagnée",
        "date_signature": "20/11/2026",
        "rythme_facturation": "mensuel",
        "devise": "EUR",
        "montant_mensuel_ht": "1000,00",
    }
    return {**base, **change}


def invoice(**change):
    base = {
        "numero_facture": "F-1",
        "numero_affaire": "HS-1",
        "client": "Client A",
        "debut_periode": "20/11/2026",
        "date_facture": "20/11/2026",
        "date_echeance": "20/12/2026",
        "devise": "EUR",
        "montant_ht": "1000,00",
        "montant_tva": "200,00",
        "statut": "payée",
    }
    return {**base, **change}


def payment(**change):
    base = {
        "numero_paiement": "P-1",
        "numero_facture": "F-1",
        "date_paiement": "25/11/2026",
        "montant_recu": "1200,00",
        "devise": "EUR",
        "statut": "reçu",
    }
    return {**base, **change}


def small(deals=None, invoices=None, payments=None):
    write("affaires.csv", deals or [deal()])
    write("factures.csv", invoices or [invoice()])
    write("paiements.csv", payments or [payment()])


def run(*extra, command="rapport", folder="client", day="2026-11-30"):
    return main([command, folder, "--date", day, *extra])


def read(name):
    with open(f"{OUT}/{name}", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def report():
    with open(f"{OUT}/{REPORT}", encoding="utf-8") as f:
        return json.load(f)


def problems():
    return [(r["fichier"], r["ligne"], r["colonne"], r["a corriger"]) for r in read(FIX)]


def view(doc):
    keys = ("rule_id", "account_name", "amount_at_risk", "currency", "severity", "exposure", "recommended_action")
    hide = re.compile(r"\bD-\d{4}\b")
    return sorted([hide.sub("D", str(f[k])) for k in keys] for f in doc["findings"])


# ---- the whole journey --------------------------------------------------------------------------


def test_contract_files_pass_through_unchanged():
    shutil.copytree(SAMPLE, "client")
    assert run() == 0
    direct = build(SAMPLE, AS_OF)
    assert report()["findings"] == direct["findings"]
    assert report()["kpis"] == direct["kpis"]
    assert not (Path(OUT) / KEY_TABLE).exists()


def test_a_french_export_gives_the_same_findings_with_the_clients_references():
    write(
        "affaires.csv",
        [
            {
                "Numéro affaire": deal_key(r["deal_id"]),
                "Client": r["account_name"],
                "Étape": STAGES.get(r["stage"], r["stage"]),
                "Date signature": french_date(r["close_date"]),
                "Rythme facturation": {"monthly": "Mensuel", "annual": "Annuel"}[r["billing_cycle"]],
                "Devise": r["currency"],
                "Montant mensuel HT": french_amount(r["contracted_mrr"]),
                "Remise pct": r["discount_pct"].replace(".", ",") + " %",
                "Approbation remise": r["approval_status"].upper(),
                "Commercial": r["owner"],
                "Note interne": "confidentiel",
            }
            for r in sample("crm_deals")
        ],
        encoding="cp1252",
    )
    write(
        "factures.csv",
        [
            {
                "numero_facture": invoice_key(r["invoice_id"]),
                "numero_affaire": deal_key(r["deal_id"]),
                "client": r["account_name"],
                "debut_periode": french_date(r["billing_period_start"]),
                "date_facture": french_date(r["issue_date"]) + " 09:30",
                "date_echeance": french_date(r["due_date"]),
                "devise": r["currency"],
                "montant_ht": french_amount(r["billed_amount"]),
                "montant_tva": french_amount(r["tax_amount"]),
                "statut": STATUSES[r["status"]],
                "tentatives_prelevement": r["attempt_count"],
                "motif_echec": r["last_failure_reason"],
            }
            for r in sample("billing_invoices")
        ],
        mark="\t",
        encoding="utf-16",
    )
    write(
        "paiements.csv",
        [
            {
                "numero_paiement": "ch_" + r["settlement_id"],
                "numero_facture": invoice_key(r["invoice_id"]),
                "date_paiement": french_date(r["settlement_date"]),
                "montant_recu": french_amount(r["settled_amount"]) + " €" * (r["currency"] == "EUR"),
                "devise": r["currency"],
                "moyen_paiement": r["payment_method"],
                "statut": PAID[r["status"]],
                "devise_demandee": r["instructed_currency"],
                "montant_demande": french_amount(r["instructed_amount"]),
            }
            for r in sample("bank_settlements")
        ],
    )
    shutil.copy(SAMPLE / "fx_rates.csv", "client/taux_de_change.csv")
    before = {p.name: p.read_bytes() for p in Path("client").iterdir()}
    assert run("--dates", "jma") == 0
    direct = build(SAMPLE, AS_OF)
    assert view(report()) == view(direct)
    assert report()["kpis"] == direct["kpis"]
    assert before == {p.name: p.read_bytes() for p in Path("client").iterdir()}

    register = read(REGISTER)
    assert len(register) == len(direct["findings"])
    unbilled = next(r for r in register if r["probleme"] == french.RULES["R1_UNBILLED_WON"])
    key = re.fullmatch(r"affaires.csv ligne (\d+)", unbilled["preuves"])
    source = sample("crm_deals")[int(key[1]) - 2]
    assert unbilled["reference"] == deal_key(source["deal_id"])
    assert unbilled["reference"] in unbilled["a_faire"]
    assert not any(re.search(r"\b(D-\d{4}|INV-\d{5}|STL-\d{5})\b", " ".join(r.values())) for r in register)

    page = Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")
    assert page.count("<li><div") == 5
    assert "104\u202f117,74\u00a0€" in page
    assert "encodage Windows" in page
    assert "confidentiel" not in page
    assert "<script" not in page
    assert {r["votre reference"] for r in read(KEY_TABLE)} >= {unbilled["reference"]}


def test_a_minimal_client_gets_a_report_and_is_told_what_was_not_checked(capsys):
    small()
    assert run() == 0
    page = Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")
    assert "Rien à signaler" in page
    for text in ("(R3)", "(R6)", "urgence d&#x27;un impayé", "tout doit être en euros", "seuils par défaut"):
        assert text in page, text
    assert "plan_tier" not in page
    assert "Ouvrez : output/mon-rapport/RESUME.html" in capsys.readouterr().out


def test_client_text_is_shown_and_never_executed():
    small(
        deals=[deal(client="<b>A & B</b>")],
        invoices=[invoice(numero_facture="=1+1", statut="en retard")],
        payments=[payment(numero_facture="")],
    )
    assert run() == 0
    page = Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")
    assert "&lt;b&gt;A &amp; B&lt;/b&gt;" in page
    assert "<b>" not in page
    assert {r["reference"] for r in read(REGISTER)} == {"'=1+1", "P-1"}


def test_later_documents_are_left_out_and_announced():
    late = invoice(numero_facture="F-2", date_facture="01/12/2026", date_echeance="31/12/2026")
    small(invoices=[invoice(), late])
    assert run() == 0
    assert "1 facture(s) émise(s) après cette date" in Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")


def test_optional_columns_of_a_template_can_stay_empty(capsys):
    assert main(["modeles", "client"]) == 0
    with open("client/affaires.csv", "a", encoding="utf-8", newline="") as f:
        f.write("HS-1;Client A;gagnée;20/11/2026;mensuel;EUR;1000,00;;;\r\n")
        f.write("HS-2;Client B;négociation;20/11/2026;mensuel;EUR;500,00;;;Paul\r\n")
    with open("client/factures.csv", "a", encoding="utf-8", newline="") as f:
        f.write("F-1;HS-1;Client A;20/11/2026;20/11/2026;20/12/2026;EUR;1000,00;200,00;payée;;\r\n")
    with open("client/paiements.csv", "a", encoding="utf-8", newline="") as f:
        f.write("P-1;F-1;25/11/2026;1200,00;EUR;;reçu;;\r\n")
    capsys.readouterr()
    assert run() == 0
    lines = said(capsys)
    assert "- Pas de colonne de remise : les remises non autorisées (R3) ne sont pas contrôlées." in lines
    assert "- Pas de montant demandé au payeur : les écarts de change (R6) ne sont pas contrôlés." in lines
    assert not any("commercial" in line for line in lines)
    owners = [row.split(",")[-1] for row in Path(f"{OUT}/prepare/crm_deals.csv").read_text("utf-8").splitlines()[1:]]
    assert owners == ["Non renseigné", "Paul"]


@pytest.mark.parametrize(
    "change", [{"remise_pct": "20", "approbation_remise": ""}, {"remise_pct": "", "approbation_remise": "refusée"}]
)
def test_half_a_discount_is_never_completed(change):
    small(deals=[deal(**change)])
    assert run() == 1
    assert [(p[2], p[3]) for p in problems()] == [
        (next(k for k, v in change.items() if not v), "cette case ne peut pas être vide")
    ]


def test_a_discount_given_for_one_deal_is_asked_for_all():
    with_discount = {"remise_pct": "20", "approbation_remise": "refusée"}
    small(deals=[deal(**with_discount), deal(numero_affaire="HS-2", remise_pct="", approbation_remise="")])
    assert run() == 1
    assert {(p[1], p[2]) for p in problems()} == {("3", "remise_pct"), ("3", "approbation_remise")}


# ---- what is wrong, in plain words --------------------------------------------------------------


@pytest.mark.parametrize(
    ("deals", "invoices", "payments", "expected"),
    [
        ([deal(etape="soldée")], None, None, ("affaires.csv", "2", "etape", "mot non reconnu")),
        ([deal(montant_mensuel_ht="1,234")], None, None, ("affaires.csv", "2", "montant_mensuel_ht", "1234 ou 1,234")),
        ([deal(montant_mensuel_ht="0")], None, None, ("affaires.csv", "2", "montant_mensuel_ht", "supérieur à zéro")),
        ([deal(client="=A1")], None, None, ("affaires.csv", "2", "client", "ne peut pas commencer")),
        ([deal(), deal()], None, None, ("affaires.csv", "3", "numero_affaire", "déjà utilisée à la ligne 2")),
        (
            None,
            [invoice(numero_affaire="HS-9")],
            None,
            ("factures.csv", "2", "numero_affaire", "introuvable dans affaires"),
        ),
        (None, [invoice(numero_affaire="")], None, ("factures.csv", "2", "numero_affaire", "ne peut pas être vide")),
        (None, [invoice(date_echeance="31/11/2026")], None, ("factures.csv", "2", "date_echeance", "n'existe pas")),
        (None, [invoice(date_echeance="19/11/2026")], None, ("factures.csv", "2", "date_echeance", "avant la date")),
        (None, [invoice(montant_ht="-10,00")], None, ("factures.csv", "2", "montant_ht", "négatifs")),
        (None, [invoice(montant_ht="12,3456")], None, ("factures.csv", "2", "montant_ht", "trop de décimales")),
        (None, [invoice(statut="échec")], None, ("factures.csv", "2", "motif_echec", "motif")),
        (None, None, [payment(numero_facture="F-9")], ("paiements.csv", "2", "numero_facture", "introuvable")),
        (None, None, [payment(date_paiement="hier")], ("paiements.csv", "2", "date_paiement", "date illisible")),
    ],
)
def test_each_mistake_names_the_file_line_and_column(deals, invoices, payments, expected):
    small(deals, invoices, payments)
    assert run() == 1
    file, line, column, text = expected
    found = problems()
    assert [f[:3] for f in found] == [(file, line, column)]
    assert text in found[0][3]


def test_all_mistakes_come_at_once_without_a_report_or_a_value_on_screen(capsys):
    rows = [invoice(numero_facture=f"F-{i}", statut="CONFIDENTIEL") for i in range(1, 6)]
    small(deals=[deal(devise="yen")], invoices=rows)
    assert run() == 1
    shown = capsys.readouterr().out
    assert "6 point(s) à corriger" in shown
    assert "ligne(s) 2, 3, 4…" in shown
    assert "CONFIDENTIEL" not in shown
    assert {r["valeur"] for r in read(FIX)} == {"yen", "CONFIDENTIEL"}
    assert sorted(p.name for p in Path(OUT).iterdir()) == [FIX]


def test_an_old_report_never_survives_a_failed_check():
    small()
    assert run() == 0
    small(deals=[deal(etape="?")])
    assert run() == 1
    assert sorted(p.name for p in Path(OUT).iterdir()) == [FIX]
    small()
    assert run(command="verifier") == 0
    assert sorted(p.name for p in Path(OUT).iterdir()) == ["prepare"]


def test_a_missing_rate_is_asked_for_and_never_filled_in():
    small(deals=[deal(devise="USD")], invoices=[invoice(devise="USD")], payments=[payment(devise="USD")])
    write("taux_de_change.csv", [{"date": "29/11/2026", "devise": "USD", "taux_pour_1_eur": "1,08", "source": "BCE"}])
    assert run() == 1
    assert "1 EUR en USD au 30/11/2026" in problems()[0][3]


def test_shared_columns_come_in_pairs():
    small(deals=[deal(remise_pct="20")])
    assert run() == 1
    assert problems() == [("affaires.csv", "1", "", "colonne(s) manquante(s) : approbation_remise")]


@pytest.mark.parametrize(
    ("change", "text"),
    [
        (lambda p: p.unlink(), "fichier manquant"),
        (lambda p: p.rename(p.with_suffix(".xlsx")), "fichier Excel trouvé"),
        (lambda p: p.write_bytes(b"PK\x03\x04rest"), "classeur Excel renommé"),
        (lambda p: p.write_bytes(b""), "le fichier est vide"),
        (lambda p: p.write_bytes(b"a\x00b"), "pas un texte lisible"),
        (lambda p: p.write_bytes(b"\x81\x8d"), "pas un texte lisible"),
        (lambda p: p.write_text(p.read_text("utf-8-sig").splitlines()[0]), "aucune ligne"),
        (lambda p: p.write_text("un;deux\n1;2\n"), "colonne(s) manquante(s) : numero_facture, numero_affaire"),
        (
            lambda p: p.write_text("\n".join(x + ";Client" for x in p.read_text("utf-8-sig").splitlines())),
            "la même information",
        ),
        (lambda p: p.write_text(p.read_text("utf-8-sig") + "a;b\n"), "2 cases au lieu de 10"),
        (lambda p: shutil.copy(p, p.with_name("billing_invoices.csv")), "gardez-en un seul"),
        (lambda p: (p.rename("ailleurs.csv"), p.symlink_to("../ailleurs.csv")), "pas un raccourci"),
        (lambda p: p.write_bytes(b"x" * (MAX_FILE_BYTES + 1)), "trop gros"),
    ],
)
def test_an_unusable_file_is_one_clear_problem(change, text):
    small()
    change(Path("client/factures.csv"))
    assert run() == 1
    assert len(problems()) == 1
    assert problems()[0][0] == "factures.csv"
    assert text in problems()[0][3]


def test_too_many_rows_or_references(monkeypatch):
    small(deals=[deal(), deal(numero_affaire="HS-2")])
    with monkeypatch.context() as patch:
        patch.setattr("onboarding.reading.MAX_DATA_ROWS", 1)
        assert run() == 1
    assert "trop de lignes" in problems()[0][3]
    small()
    with monkeypatch.context() as patch:
        patch.setattr("onboarding.prepare.KEYS", {"crm_deals": ("deal_id", "D-", 0, "affaires")})
        patch.setattr("onboarding.prepare.REFERENCES", {})
        assert run() == 1
    assert "trop pour un seul rapport" in problems()[0][3]


def test_a_field_too_large_for_csv_is_reported():
    small()
    with open("client/paiements.csv", "a", encoding="utf-8") as f:
        f.write('"' + "x" * 200_000)
    assert run() == 1
    assert "mal formé" in problems()[0][3]


def test_a_client_without_any_payment_is_accepted_and_told():
    small()
    path = Path("client/paiements.csv")
    path.write_text(path.read_text("utf-8-sig").splitlines()[0], "utf-8")
    assert run() == 0
    assert "Aucun paiement fourni" in Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")


# ---- cells --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ("1234,56", "1234.56"),
        ("1234.56", "1234.56"),
        ("1 234,56", "1234.56"),
        ("1\u202f234\u00a0567,8 €", "1234567.8"),
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("1'234.50", "1234.50"),
        ("1.234.567", "1234567"),
        ("1,234,567.89", "1234567.89"),
        ("1 234", "1234"),
        ("0,123", "0.123"),
        ("1234", "1234"),
        ("-5,00", "-5.00"),
    ],
)
def test_amounts_with_one_reading_are_converted(raw, value):
    assert convert.amount(raw) == value


@pytest.mark.parametrize(
    "raw",
    ["1,234", "12.345", "999,999", "1 23,00", "1.234,567.8", "12,34,56", "1e3", "abc", "€", "1.234.56", "1,2 3", "١٢"],
)
def test_amounts_with_no_or_two_readings_are_refused(raw):
    with pytest.raises(convert.UnreadableError):
        convert.amount(raw)


def test_a_rate_or_a_percentage_always_reads_a_decimal_mark():
    assert convert.number("1,076") == "1.076"
    assert convert.number("12.5 %") == "12.5"
    with pytest.raises(convert.UnreadableError):
        convert.number("1 076")


@pytest.mark.parametrize(
    ("values", "order"),
    [
        (["13/01/2026"], "jma"),
        (["01/13/2026"], "mja"),
        (["12/12/2026"], None),
        (["2026-01-13"], None),
        (["13/01/2026", "01/13/2026"], "conflit"),
    ],
)
def test_the_file_proves_its_date_order_or_nothing_is_assumed(values, order):
    assert convert.day_order(values) == order


def test_dates():
    assert convert.iso_date("2026-1-5T10:00:00Z", None) == "2026-01-05"
    assert convert.iso_date("3.4.2026", "jma") == "2026-04-03"
    assert convert.iso_date("3/4/2026", "mja") == "2026-03-04"
    for order, text in ((None, "--dates"), ("conflit", "mélange")):
        with pytest.raises(convert.UnreadableError, match=text):
            convert.iso_date("03/04/2026", order)


def test_an_ambiguous_file_needs_the_clients_answer():
    dates = {"debut_periode": "02/11/2026", "date_facture": "02/11/2026", "date_echeance": "02/12/2026"}
    small(
        deals=[deal(date_signature="02/11/2026")],
        invoices=[invoice(**dates)],
        payments=[payment(date_paiement="05/11/2026")],
    )
    assert run() == 1
    assert {p[2] for p in problems()} == {"date_signature", *dates, "date_paiement"}
    assert run("--dates", "jma") == 0
    prepared = Path(f"{OUT}/prepare/billing_invoices.csv").read_text(encoding="utf-8")
    assert "2026-11-02,2026-11-02,2026-12-02" in prepared


# ---- texts --------------------------------------------------------------------------------------


def test_every_next_step_has_a_french_text():
    actions = {f["recommended_action"] for f in build(SAMPLE, AS_OF)["findings"]}
    actions |= {f["recommended_action"] for f in build(ROOT / "blind_test_data", date(2027, 1, 31))["findings"]}
    actions |= {*r2.ACTIONS.values(), *r4.ACTIONS.values(), *r5.ACTIONS.values(), *r7.ACTIONS.values()}
    actions |= {r5.CURRENCY_HOLD, r5.PAYMENT_HOLD, "Escalate today. " + r5.PAYMENT_HOLD}
    assert not [a for a in actions if french.step(a) == a]
    assert french.step("Escalate today. " + r5.PAYMENT_HOLD).startswith(
        "Urgent, à traiter aujourd'hui. Ne pas relancer"
    )
    assert french.step("Something new.") == "Something new."


def test_every_validation_message_has_a_french_text():
    source = (ROOT / "engine" / "schema.py").read_text(encoding="utf-8")
    for expected in (
        "a non-empty value",
        "a unique primary key (already used on row 2)",
        "a date in YYYY-MM-DD format",
        "a valid calendar date in YYYY-MM-DD format",
        "a value >= 0",
        "a value <= 100",
        "a whole number",
        "a decimal number with at most 2 decimals",
        "a decimal number with a dot separator",
        "text not starting with =, +, -, @, tab or carriage return (formula injection)",
        "at most 120 characters",
        "one of EUR, USD",
        "policy key x exactly once (POL-R1), found 2",
        "unit days for x",
        "a whole number of days for x",
        "a EUR/USD rate on 2026-11-30 (FX-R1)",
        *re.findall(r'"([^"\n]*\((?:DEAL|INV|STL)-R\d\))"', source),
    ):
        text = french.explain(expected)
        assert text, expected
        assert "refusée par le contrôle" not in text, expected
    assert french.explain("an existing crm_deals.deal_id") is None
    assert "new rule" in french.explain("new rule")


def test_the_catalogue_matches_the_contracts():
    for source in SOURCES:
        contract = json.loads((ROOT / "contracts" / f"{source.contract}.contract.json").read_text(encoding="utf-8"))
        assert {c.name for c in source.columns} == {c["name"] for c in contract["columns"]}
        for column in contract["columns"]:
            words = WORDS.get(f"{source.contract}.{column['name']}")
            if words is not None:
                assert set(words) == set(column["values"])
    with (SAMPLE / "revops_policy.csv").open(encoding="utf-8", newline="") as f:
        assert [r[:4] for r in list(csv.reader(f))[1:]] == [list(r[:4]) for r in DEFAULT_POLICY]


def test_columns_filled_in_silently_are_read_by_no_rule():
    hidden = {c.name for s in SOURCES for c in s.columns if c.hidden and s.contract == "crm_deals"}
    code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "engine").rglob("*.py"))
    assert hidden == {"plan_tier", "payment_terms_days"}
    assert not [name for name in hidden if name in code]


def test_the_guide_names_every_column_and_only_real_commands():
    guide = (ROOT / "docs" / "guide-vos-donnees.md").read_text(encoding="utf-8")
    assert not [c.label for s in SOURCES[:3] for c in s.columns if not c.hidden and f"`{c.label}`" not in guide]
    assert set(re.findall(r"python3 -m onboarding (\w+)", guide)) == {"modeles", "verifier", "rapport"}


# ---- command line -------------------------------------------------------------------------------


def test_templates_can_be_filled_in_and_are_never_overwritten(capsys):
    assert main(["modeles", "client"]) == 0
    assert sorted(p.name for p in Path("client").iterdir()) == sorted(NAMES.values())
    assert run() == 1
    assert {p[0] for p in problems()} == {"affaires.csv", "factures.csv"}
    for name, row in (
        ("affaires.csv", deal(commercial="X", remise_pct="0", approbation_remise="non requise")),
        ("factures.csv", invoice(tentatives_prelevement="1", motif_echec="")),
        ("paiements.csv", payment(moyen_paiement="virement", devise_demandee="", montant_demande="")),
    ):
        with open(f"client/{name}", "a", encoding="utf-8", newline="") as f:
            header = Path(f"client/{name}").read_text("utf-8-sig").splitlines()[0].split(";")
            csv.writer(f, delimiter=";").writerow(row[h] for h in header)
    assert run() == 0
    assert main(["modeles", "client"]) == 2
    assert "existe déjà" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["rapport", "client"],
        ["rapport", "client", "--date", "demain"],
        ["rapport", "absent", "--date", "2026-11-30"],
        ["rapport", "../x", "--date", "2026-11-30"],
        ["rapport", "client", "--date", "2026-11-30", "--sortie", "client/out"],
        ["rapport", "client", "--date", "2026-11-30", "--sortie", "output"],
        ["rapport", "client/affaires.csv", "--date", "2026-11-30"],
        ["rapport", "output/a", "--date", "2026-11-30", "--sortie", "output/a"],
        ["rapport", "output/a", "--date", "2026-11-30", "--sortie", "output/a/b"],
        ["rapport", "output/a/b", "--date", "2026-11-30", "--sortie", "output/a"],
        ["modeles", "/tmp/ailleurs"],
    ],
)
def test_usage_errors_change_nothing(argv, tmp_path, capsys):
    small()
    (tmp_path / "output" / "a" / "b").mkdir(parents=True)
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    assert main(argv) == 2
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before
    assert str(tmp_path) not in capsys.readouterr().err


def test_a_linked_output_is_refused_and_a_crash_says_nothing_private(tmp_path, monkeypatch, capsys):
    small()
    (tmp_path / OUT).mkdir(parents=True)
    (tmp_path / OUT / "prepare").symlink_to(tmp_path / "client")
    assert run() == 2
    assert (tmp_path / "client" / "affaires.csv").exists()
    (tmp_path / OUT / "prepare").unlink()

    def broken(*_args):
        raise RuntimeError(str(tmp_path))

    monkeypatch.setattr("onboarding.__main__.build", broken)
    assert run() == 3
    assert str(tmp_path) not in capsys.readouterr().err
    monkeypatch.setattr("onboarding.__main__.build", lambda *_: {"status": "blocked"})
    assert run() == 3


def test_the_step_is_offline_and_uses_the_standard_library():
    code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "onboarding").glob("*.py"))
    assert not re.search(r"^\s*(?:from|import) (?:socket|urllib|http|ssl|smtplib|ftplib)", code, re.M)
    users = [p.name for p in (ROOT / "onboarding").glob("*.py") if "subprocess" in p.read_text(encoding="utf-8")]
    assert users == ["guided.py"]
    assert code.count("subprocess.run(") == 1
    assert 'subprocess.run(["/usr/bin/open", str(path)], check=False)' in code


# ---- exactly what is said -----------------------------------------------------------------------


def said(capsys):
    return [line.strip() for line in capsys.readouterr().out.splitlines()]


def test_what_was_converted_is_said_once_per_file(capsys):
    small(invoices=[{**invoice(date_facture="20/11/2026 08:00"), "Note": "x", "": ""}])
    assert run(command="verifier") == 0
    assert said(capsys) == [
        "- affaires.csv : séparateur point-virgule, dates lues en jour/mois/année",
        "- factures.csv : séparateur point-virgule, 1 colonne(s) ignorée(s), dates lues en jour/mois/année, "
        "heures ignorées",
        "- paiements.csv : séparateur point-virgule, dates lues en jour/mois/année",
        "- Pas de colonne de remise : les remises non autorisées (R3) ne sont pas contrôlées.",
        "- Pas de colonne « commercial » : le nom est noté « Non renseigné ».",
        "- Pas de nombre de tentatives : l'urgence d'un impayé dépend seulement du retard.",
        "- Pas de moyen de paiement : le rapport indique « virement » sans l'avoir vérifié.",
        "- Pas de montant demandé au payeur : les écarts de change (R6) ne sont pas contrôlés.",
        "- Pas de taux de change : tout doit être en euros.",
        "- Pas de fichier de seuils : les seuils par défaut du projet sont utilisés.",
        "Fichiers corrects : affaires.csv 1 ligne(s), factures.csv 1 ligne(s), paiements.csv 1 ligne(s).",
        "Vous pouvez lancer : python -m onboarding rapport client --date 2026-11-30",
    ]


def test_american_and_iso_dates_are_named_only_when_they_apply(capsys):
    american = {"debut_periode": "11/20/2026", "date_facture": "11/20/2026", "date_echeance": "12/20/2026"}
    small(deals=[deal(date_signature="2026-11-20")], invoices=[invoice(**american)])
    assert run(command="verifier") == 0
    lines = said(capsys)
    assert "- affaires.csv : séparateur point-virgule" in lines
    assert "- factures.csv : séparateur point-virgule, dates lues en mois/jour/année" in lines


def test_problems_are_grouped_counted_and_sorted(capsys):
    three = [invoice(numero_facture=f"F-{i}", statut="?") for i in (1, 2, 3)]
    small(invoices=three)
    assert run() == 1
    assert any("ligne(s) 2, 3, 4 : mot non reconnu" in line for line in said(capsys))
    bad = dict.fromkeys(
        ("date_facture", "date_echeance", "debut_periode", "montant_ht", "montant_tva", "devise", "statut"), "?"
    )
    small(
        deals=[deal(etape="?", rythme_facturation="?", devise="?", montant_mensuel_ht="?", date_signature="?")],
        invoices=[invoice(**bad)],
    )
    assert run() == 1
    lines = said(capsys)
    assert "12 point(s) à corriger. Aucun rapport n'a été créé." in lines
    assert not any("autre(s) type(s)" in line for line in lines)
    found = [(p[0], p[1], p[2]) for p in problems()]
    assert found == sorted(found)
    small(
        deals=[deal(etape="?", rythme_facturation="?", devise="?", montant_mensuel_ht="?", date_signature="?")],
        invoices=[invoice(**bad)],
        payments=[payment(statut="?")],
    )
    assert run() == 1
    assert "… et 1 autre(s) type(s) d'erreur." in said(capsys)


def test_the_correction_file_gives_each_value_in_the_order_of_the_lines():
    small(invoices=[invoice(numero_facture="F-1", statut="?"), invoice(numero_facture="F-2", montant_ht="7,001")])
    assert run() == 1
    assert [(r["ligne"], r["colonne"], r["valeur"]) for r in read(FIX)] == [
        ("2", "statut", "?"),
        ("3", "montant_ht", "7,001"),
    ]
    small(invoices=[invoice(numero_facture="F-1", montant_tva="0,123"), invoice(numero_facture="F-2", devise="")])
    assert run() == 1
    assert [(r["ligne"], r["colonne"], r["valeur"]) for r in read(FIX)] == [
        ("2", "montant_tva", "0.123"),
        ("3", "devise", ""),
    ]


def test_a_date_order_is_not_mentioned_for_iso_dates(capsys):
    iso = {"debut_periode": "2026-11-20", "date_facture": "2026-11-20", "date_echeance": "2026-12-20"}
    small([deal(date_signature="2026-11-20")], [invoice(**iso)], [payment(date_paiement="2026-11-25")])
    assert run("--dates", "jma") == 0
    assert not any("dates lues" in line for line in said(capsys))


def test_the_page_counts_each_type_and_marks_only_high_severity():
    small(invoices=[invoice(montant_ht="1050,00", montant_tva="210,00")], payments=[payment(montant_recu="1260,00")])
    assert run() == 0
    page = Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")
    assert "<h2>À faire</h2>" in page
    assert '<tr><td>Peut-être dû à des clients</td><td class="n">1</td><td class="n">50,00\u00a0€</td></tr>' in page
    assert page.count("<tr><td>") == 1
    assert 'class="high"' not in page
    small(invoices=[invoice()], payments=[payment(statut="rejeté")])
    assert run() == 0
    page = Path(f"{OUT}/{PAGE}").read_text(encoding="utf-8")
    assert '<span class="high">Facture notée payée, encaissement différent</span>' in page


def test_the_largest_allowed_file_is_read(monkeypatch):
    small()
    size = max(p.stat().st_size for p in Path("client").iterdir())
    monkeypatch.setattr("onboarding.reading.MAX_FILE_BYTES", size)
    assert run() == 0


def test_a_payment_without_an_invoice_shows_no_client():
    small(payments=[payment(), payment(numero_paiement="P-2", numero_facture="")])
    assert run() == 0
    (row,) = read(REGISTER)
    small(payments=[payment(statut="rejeté")])
    assert run() == 0
    assert read(REGISTER)[0]["client"] == "Client A"
    assert (row["reference"], row["client"], row["probleme"]) == ("P-2", "", "Argent reçu sans facture valable")
