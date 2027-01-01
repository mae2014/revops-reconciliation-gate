"""Files recognised by their columns, and Excel cells: docs/onboarding-files.md, rule by rule."""

import csv
import random
import re
import shutil
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from onboarding import ledgers, tables, workbook
from onboarding.__main__ import main
from onboarding.aside import Numbers
from onboarding.convert import UnreadableError, swapped
from onboarding.workbook import SheetReader, Style, Workbook, style_of
from tests import test_onboarding as five
from tests.test_ledgers import CONTRACT, CUTOFF, INVOICE, RECEIPT, SCENARIO, answers
from tests.xlsx_files import Cell, book, day

TITLES = {"contrats": CONTRACT, "factures": INVOICE, "paiements": RECEIPT}


def sheet(base, *rows, title=()):
    rows = [{**base, **row} for row in rows or ({},)]
    columns = list(dict.fromkeys(c for row in rows for c in row))
    return [*title, columns, *([row.get(c, "") for c in columns] for row in rows)]


def three(contracts=({},), invoices=({},), receipts=({},)):
    return {
        "Nos contrats": sheet(CONTRACT, *contracts),
        "Facturation": sheet(INVOICE, *invoices),
        "Banque": sheet(RECEIPT, *receipts),
    }


def read(folder):
    return ledgers.read(folder, CUTOFF, None, 5)


def texts(out):
    return [p.text for p in out.problems]


def cells(path, **options):
    """Every line of the first sheet, as (line, cells, broken)."""
    with Workbook(path) as opened:
        reader = SheetReader(opened, opened.sheets[0])
        return [(reader.line_num, row, dict(reader.broken)) for row in reader]


# ---- The same company, in one workbook -----------------------------------------------------------------


def typed(text, column):
    """What a person's Excel really holds: numbers and dates, not texts."""
    if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", text):
        return day(*(int(x) for x in reversed(text.split("/"))))
    if column in ("HT", "TVA", "Montant HT", "Crédit", "Frais", "Retenue à la source") and text.strip():
        bare = re.sub(r"[\s\u00a0\u202f]", "", text).replace(",", ".")
        if re.fullmatch(r"-?[0-9]{4,}(\.[0-9]+)?", bare):
            return Cell(float(Decimal(bare)), "#,##0")
    return text


def test_the_fictional_company_in_one_workbook_gives_the_same_answers(tmp_path):
    sheets, numbers = {}, 0
    for name in TITLES:
        with (SCENARIO / "exports" / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
            header, *rows = csv.reader(f, delimiter=";")
        sheets[f"Feuille {name}"] = [
            header,
            *([typed(cell, col) for cell, col in zip(row, header, strict=True)] for row in rows),
        ]
        numbers += sum(isinstance(cell, Cell) for row in sheets[f"Feuille {name}"] for cell in row)
    assert numbers > 200
    book(tmp_path / "Suivi 2026.xlsx", sheets)
    excel, text = read(tmp_path), ledgers.read(SCENARIO / "exports", CUTOFF, None, 5)
    place = "Suivi 2026.xlsx, feuille « Feuille paiements » ligne"
    renamed = {(k, key.replace(place, "paiements.csv ligne")): v for (k, key), v in answers(excel.records).items()}
    assert not excel.problems
    assert renamed == answers(text.records)
    assert len(renamed) == 22
    assert len(excel.splits) == len(text.splits) == 1


# ---- Cells ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "code", "expected"),
    [
        (400000, "#,##0", "400000"),
        (1234.5600000000001, "General", "1234.56"),
        (0.1 + 0.2, "0.00", "0.3"),
        (1.234, "General", "1.2340"),  # never 1234
        (-999.125, "General", "-999.1250"),
        (1e-7, "General", "0.0000001"),
        (-0.0, "General", "0"),
        (0.155, "0.0%", "15.5%"),
        (46356, "dd/mm/yyyy", "2026-11-30"),
        (46356, "mm-dd-yy", "2026-11-30"),
        (46356, "[$-40C]d mmmm yyyy;@", "2026-11-30"),
        (46356, "mmm", "2026-11-30"),
        (46356.5, 'yyyy"-"mm\\-dd hh:mm', "2026-11-30T12:00:00"),
        (46356.9999999999, "dd/mm/yyyy", "2026-11-30T23:59:59"),
        (61, "dd/mm/yyyy", "1900-03-01"),
        (60, "dd/mm/yyyy", "60"),  # 29 February 1900 exists only in Excel
        (-3, "dd/mm/yyyy", "-3"),
        (0.5, "hh:mm", "0.5"),
        (42, "00000", "00042"),
        (42, '"FAC-"000', "FAC-042"),
        (42, '"FAC"\\-000', "FAC-042"),
        (42, '\\F\\A\\C\\-000;"x"', "FAC-042"),
        (4200, '#,##0" FCFA"', "4200"),
        (4200, '"€ "#,##0.00_)', "4200"),
        (4200, "#\\ ##0", "4200"),
        (4200, '0" j"', "4200"),
        (4200, '"d;y"#,##0', "4200"),
        (4200, "[Red]#,##0;[Blue]-#,##0", "4200"),
    ],
)
def test_a_number_says_what_excel_shows(tmp_path, value, code, expected):
    path = book(tmp_path / "a.xlsx", {"A": [[Cell(value, code)]]})
    assert cells(path) == [(1, [expected], {})]


def test_both_calendars_of_excel(tmp_path):
    path = book(tmp_path / "a.xlsx", {"A": [[day(2026, 11, 30, mac=True)]]}, mac=True)
    assert cells(path) == [(1, ["2026-11-30"], {})]


@pytest.mark.parametrize(
    ("cell", "why"),
    [
        (Cell(xml='<c r="{ref}" t="e"><v>#REF!</v></c>'), "erreur Excel"),
        (Cell(xml='<c r="{ref}"><f>A1*2</f></c>'), "formule sans résultat"),
        (Cell(xml='<c r="{ref}"><f>A1*2</f><v></v></c>'), "formule sans résultat"),
        (Cell("FAC-1", struck=True), "texte barré"),
        (Cell(10, struck=True), "texte barré"),
        (Cell(10**15), "plus de 15 chiffres"),
        (Cell(2026001, "0000\\-000"), "format de la cellule"),
        (Cell(12, '"FAC-"#'), "format de la cellule"),
        (Cell(12, '"FAC-"General'), "format de la cellule"),
    ],
)
def test_a_cell_that_cannot_be_trusted_is_never_read(tmp_path, cell, why):
    ((_, row, broken),) = cells(book(tmp_path / "a.xlsx", {"A": [["x", cell]]}))
    assert row[1] == ""
    assert why in broken[1]


def test_other_cells(tmp_path):
    raw = [
        Cell(xml='<c r="{ref}" t="b"><v>1</v></c>'),
        Cell(xml='<c r="{ref}" t="b"><v>0</v></c>'),
        Cell(xml='<c r="{ref}" t="str"><f>A1</f><v>oui</v></c>'),
        Cell(xml='<c r="{ref}" t="d"><v>2026-11-30</v></c>'),
        Cell(xml='<c t="inlineStr"><is><r><t>a</t></r><r><t>b_x0041_</t></r><rPh><t>no</t></rPh></is></c>'),
        Cell(xml='<c r="{ref}" t="str"><f>A1</f><v></v></c>'),
        Cell(xml='<c r="{ref}" t="s"/>'),
        Cell(xml='<c r="{ref}"/>'),
        "fin",
    ]
    path = book(tmp_path / "a.xlsx", {"A": [raw]})
    assert cells(path) == [(1, ["VRAI", "FAUX", "oui", "2026-11-30", "abA", "", "", "", "fin"], {})]


def test_formats_without_a_closed_quote_stay_plain():
    assert style_of('"abc') == Style()
    assert style_of("") == Style()


# ---- What a wrong cell does ----------------------------------------------------------------------------


OTHER = {"N° contrat": "K2", "Client": "Autre"}


def two(**change):
    """Two customers, so that one can leave the control."""
    sheets = three(
        ({}, OTHER),
        ({}, {"N° facture": "FAC-2", "N° contrat": "K2", "Client": "Autre"}),
        ({}, {"Libellé": "VIR FAC-2", "Client": "Autre"}),
    )
    for name, (line, column, value) in change.items():
        rows = sheets[{"contrats": "Nos contrats", "factures": "Facturation", "paiements": "Banque"}[name]]
        rows[line - 1][rows[0].index(column)] = value
    return sheets


BAD = Cell(xml='<c r="{ref}" t="e"><v>#N/A</v></c>')


@pytest.mark.parametrize(
    ("place", "out_of_control", "suspended", "everyone"),
    [
        ({"factures": (3, "HT", BAD)}, ["Autre"], [], False),
        ({"contrats": (3, "Client", BAD)}, ["Autre"], [], False),
        ({"factures": (3, "Observation", Cell("rien", struck=True))}, ["Autre"], [], False),
        ({"paiements": (3, "Crédit", BAD)}, [], ["Autre"], False),  # not an empty amount
        ({"paiements": (3, "Libellé", BAD)}, [], ["Autre"], False),
    ],
)
def test_a_wrong_cell_sets_its_line_aside(tmp_path, place, out_of_control, suspended, everyone):
    book(tmp_path / "a.xlsx", two(**place))
    out = read(tmp_path)
    ((name, (line, column, _)),) = place.items()
    (problem,) = out.problems
    assert (problem.line, problem.column, problem.value) == (line, column, "")
    assert {"contrats": "Nos contrats", "factures": "Facturation", "paiements": "Banque"}[name] in problem.file
    assert (out.aside.out, out.aside.suspended, out.aside.everyone) == (out_of_control, suspended, everyone)


def test_a_line_struck_through_from_end_to_end_is_not_an_empty_line(tmp_path):
    sheets = two()
    sheets["Banque"][2] = [Cell(text, struck=True) if text else "" for text in sheets["Banque"][2]]
    book(tmp_path / "a.xlsx", sheets)
    out = read(tmp_path)
    assert [(p.line, p.text) for p in out.problems] == [(3, workbook.STRUCK)]
    assert out.aside.everyone  # nothing on the line can say whose payment it was


def test_a_wrong_cell_in_an_unused_column_changes_nothing(tmp_path):
    sheets = three()
    sheets["Banque"][0].append("Solde")
    sheets["Banque"][1].append(BAD)
    book(tmp_path / "a.xlsx", sheets)
    out = read(tmp_path)
    assert not out.problems
    assert "a.xlsx, feuille « Banque » : 1 colonne(s) ignorée(s)" in out.notes


def test_merged_cells_are_not_taken_for_empty_ones(tmp_path):
    sheets = two()
    at = sheets["Facturation"][0].index("Observation")
    sheets["Facturation"][1][at] = "annulée"
    ref = f"{chr(65 + at)}2:{chr(65 + at)}3"
    path = book(tmp_path / "a.xlsx", {"F": sheets["Facturation"]}, merges=[ref, "AA1:AB9"])
    found = tables.find_tables  # the other two stay as texts
    path.rename(tmp_path / "f.xlsx")
    book(tmp_path / "b.xlsx", {k: v for k, v in sheets.items() if k != "Facturation"})
    problems, notes = [], []
    rows = found(tmp_path, problems, notes)[tables.INVOICES]
    assert not problems
    assert rows[0].broken == {}
    assert rows[1].broken == {"note": workbook.MERGED}
    assert [p.line for p in read(tmp_path).problems] == [3]


def test_an_amount_with_hidden_decimals_says_so(tmp_path):
    book(tmp_path / "a.xlsx", two(factures=(3, "TVA", Cell(192.5, "#,##0"))))
    (problem,) = read(tmp_path).problems
    assert "trop de décimales pour XAF" in problem.text
    assert "ARRONDI" in problem.text


# ---- Which table is which ------------------------------------------------------------------------------


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)


def test_names_do_not_matter_and_everything_is_announced(tmp_path):
    sheets = three()
    sheets["Banque"][0] = ["DATE", "libelle", " Client ", "Montant\nreçu", "Devise", "Mode", "Statut"]
    sheets["Facturation"][0][0] = "Numéro de facture"
    sheets["Facturation"][0][3] = "No. contrat"
    title = [["Entreprise (fictive)"], [], ["Export du 30/11"]]
    write_csv(tmp_path / "export_0417.csv", [*title, *sheets["Banque"]])
    book(tmp_path / "Classeur1.XLSX", {"F": [*title, *sheets["Facturation"]], "Notes": [["à faire"]], "Vide": []})
    book(tmp_path / "k.xlsm", {"K": sheets["Nos contrats"], "Ancien": sheets["Nos contrats"]}, hidden=["Ancien"])
    for name in ("~$Classeur1.xlsx", ".cache.csv", "lisez-moi.txt"):
        (tmp_path / name).write_text("x")
    (tmp_path / "vieux.xls").write_bytes(b"\xd0\xcf\x11\xe0")
    (tmp_path / "autre.numbers").mkdir()
    before = {p: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    out = read(tmp_path)
    assert not out.problems
    assert answers(out.records) == {}
    assert out.notes[:3] == [
        "contrats : k.xlsm, feuille « K », 1 ligne(s)",
        "factures : Classeur1.XLSX, feuille « F », 1 ligne(s)",
        "paiements : export_0417.csv, 1 ligne(s)",
    ]
    left = [n for n in out.notes if n.startswith("non utilisé")]
    shown = ["feuille « Notes »", "feuille « Vide »", "autre.numbers", "feuille « Ancien »", "vieux.xls"]
    assert len(left) == len(shown)
    assert all(name in note for name, note in zip(shown, left, strict=True))
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}


def test_two_tables_for_one_role_are_refused(tmp_path):
    sheets = three()
    sheets["Banque (2)"] = sheets["Banque"]
    book(tmp_path / "a.xlsx", sheets)
    (text,) = texts(read(tmp_path))
    assert "« Banque » et a.xlsx, feuille « Banque (2) » ; gardez-en un seul" in text


def test_one_table_for_two_roles_is_refused(tmp_path):
    both = {**CONTRACT, **INVOICE}
    book(tmp_path / "a.xlsx", {"Tout": sheet(both), "Banque": sheet(RECEIPT)})
    assert set(texts(read(tmp_path))) == {"ce tableau mélange deux rôles ; séparez-les"}


def test_an_old_copy_never_replaces_the_file_with_the_right_name(tmp_path):
    sheets = three()
    book(tmp_path / "copie.xlsx", sheets)
    short = [row[:3] + row[4:] for row in sheets["Banque"]]
    write_csv(tmp_path / "paiements.csv", short)
    (problem,) = read(tmp_path).problems
    assert (problem.file, problem.text) == ("paiements.csv", "colonne(s) manquante(s) : Crédit")


def test_a_near_miss_is_named(tmp_path):
    sheets = three()
    sheets["Banque"][0][3] = "Somme"
    book(tmp_path / "a.xlsx", sheets)
    (tmp_path / "b.ods").touch()
    out = read(tmp_path)
    assert [(p.file, p.text.partition(" : ")[2]) for p in out.problems] == [
        ("paiements", "Date, Libellé, Client, Crédit, Devise, Mode"),
        ("a.xlsx, feuille « Banque »", "Crédit"),
    ]
    sheets["Banque (2)"] = sheet(RECEIPT)
    book(tmp_path / "a.xlsx", sheets)
    out = read(tmp_path)
    assert not out.problems
    assert "non utilisé : a.xlsx, feuille « Banque » (ressemble aux paiements, sans : Crédit)" in out.notes


def test_a_file_that_cannot_be_read_is_named_when_a_table_is_missing(tmp_path):
    (tmp_path / "suivi.xls").touch()
    out = read(tmp_path)
    assert [p.file for p in out.problems] == ["contrats", "suivi.xls", "factures", "paiements"]


def test_totals_and_hidden_lines_are_announced(tmp_path):
    sheets = three()
    sheets["Facturation"] += [[], ["TOTAL GÉNÉRAL", "", "", "", 1000, Cell(0)], ["Sous-total :", "", "", "", "1 000"]]
    book(tmp_path / "a.xlsx", sheets, hidden_rows=[2])
    out = read(tmp_path)
    assert not out.problems
    assert "a.xlsx, feuille « Facturation » : ligne(s) de total ignorée(s) : 4, 5" in out.notes
    assert "a.xlsx, feuille « Banque » : 1 ligne(s) masquée(s) dans Excel, lue(s) comme les autres" in out.notes


@pytest.mark.parametrize("line", [["Total", "", "Garage Élan", "", "1000"], ["", "", "", "", "1000"]])
def test_only_a_bare_total_is_ignored(tmp_path, line):
    sheets = three()
    sheets["Facturation"].append(line)
    book(tmp_path / "a.xlsx", sheets)
    assert [p.line for p in read(tmp_path).problems] == [3]


# ---- Dates already swapped -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["25/03/2026", "2026-05-03"], True),
        (["03/25/2026", "2026-05-03"], True),
        (["25/03/2026", "2026-05-13"], False),  # a real date that no swap can give
        (["05/03/2026", "25/03/2026", "2026-05-03"], False),  # a swap leaves no such text
        (["25/03/2026"], False),
        (["2026-05-03", ""], False),
    ],
)
def test_the_trace_of_a_swap(values, expected):
    assert swapped(values) is expected


def test_swapped_dates_stop_everything(tmp_path):
    rows = ({"Date": day(2026, 9, 10)}, {"Date": "25/09/2026"})
    book(tmp_path / "a.xlsx", three(receipts=rows))
    out = read(tmp_path)
    assert out.records is None
    assert [(p.file, p.column) for p in out.problems] == [("a.xlsx, feuille « Banque »", "Date")]


# ---- Damaged or hostile files --------------------------------------------------------------------------


def refusal(path):
    with pytest.raises(UnreadableError) as caught:
        cells(path)
    return str(caught.value)


SHEET = "xl/worksheets/sheet1.xml"


@pytest.mark.parametrize(
    "replace",
    [
        {"xl/sharedStrings.xml": b"<sst/>"},
        {SHEET: b'<!DOCTYPE x [<!ENTITY a "b">]><worksheet><sheetData/></worksheet>'},
        {SHEET: b"<worksheet><sheetData>"},
        {SHEET: None},
        {SHEET: b'<worksheet><row r="2"/><row r="1"/></worksheet>'},
        {SHEET: b'<worksheet><row><c r="XFE1"><v>1</v></c></row></worksheet>'},
        {SHEET: b'<worksheet><row><c r="!"><v>1</v></c></row></worksheet>'},
        {SHEET: b"<worksheet><row><c><v>1e</v></c></row></worksheet>"},
        {SHEET: b"<worksheet><row><c><v>NaN</v></c></row></worksheet>"},
        {SHEET: b'<worksheet><row><c s="99"><v>1</v></c></row></worksheet>'},
        {"_rels/.rels": b"<Relationships/>"},
        {"xl/workbook.xml": b"no"},
    ],
)
def test_a_damaged_workbook_is_one_clear_message(tmp_path, replace):
    path = book(tmp_path / "a.xlsx", {"A": [["texte"]]}, replace=replace)
    assert refusal(path) == workbook.DAMAGED


def test_limits_of_a_workbook(tmp_path, monkeypatch):
    path = book(tmp_path / "a.xlsx", {"A": [["texte"]]})
    monkeypatch.setattr(workbook, "MAX_UNPACKED", 100)
    assert "trop gros une fois ouvert" in refusal(path)
    monkeypatch.undo()
    monkeypatch.setattr(workbook, "MAX_PARTS", 2)
    assert "trop gros une fois ouvert" in refusal(path)
    path.write_bytes(b"\xd0\xcf\x11\xe0" + b"x" * 50)
    assert refusal(path) == workbook.OLD_OR_LOCKED
    path.write_bytes(b"")
    assert refusal(path) == workbook.DAMAGED


def test_any_damage_is_an_error_message_and_never_a_crash(tmp_path):
    good = book(tmp_path / "a.xlsx", three()).read_bytes()
    chance = random.Random(7)
    refused = 0
    for _ in range(400):
        raw = bytearray(good)
        for _ in range(chance.choice((1, 3, 20))):
            raw[chance.randrange(len(raw))] = chance.randrange(256)
        (tmp_path / "a.xlsx").write_bytes(raw[: chance.choice((len(raw), len(raw), chance.randrange(len(raw))))])
        refused += bool(read(tmp_path).problems)
    assert refused > 100


def test_an_external_link_is_never_followed(tmp_path):
    rels = (
        b'<Relationships><Relationship Id="r1" Type="x/worksheet" Target="http://127.0.0.1/a.xml" '
        b'TargetMode="External"/></Relationships>'
    )
    path = book(tmp_path / "a.xlsx", {"A": [["texte"]]}, replace={"xl/_rels/workbook.xml.rels": rels})
    assert refusal(path) == workbook.DAMAGED


def test_a_name_never_sends_control_characters(tmp_path, capsys):
    sheets = three()
    path = tmp_path / "a.xlsx"
    book(path, sheets)
    place = tables.Table(tmp_path / "a\x1b[31m.xlsx").place
    assert "\x1b" not in place
    assert main(["carnets", str(tmp_path), "--date", "2026-11-30"]) in (0, 2)
    assert "\x1b" not in capsys.readouterr().out


# ---- The five files ------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(five.SAMPLE.parent / "contracts", tmp_path / "contracts", dirs_exist_ok=True)


def as_numbers(rows):
    def turn(column, text):
        if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", text):
            return datetime.strptime(text, "%d/%m/%Y").date()  # noqa: DTZ007
        return float(text.replace(",", ".")) if column.startswith("montant") else text

    found = [[turn(c, v) for c, v in row.items()] for row in rows]
    return [
        list(rows[0]),
        *([day(v.year, v.month, v.day) if isinstance(v, date) else v for v in row] for row in found),
    ]


def test_the_five_files_can_be_workbooks(client):
    deals, invoices, payments = [five.deal()], [five.invoice(montant_ht="900,00")], [five.payment()]
    five.small(deals, invoices, payments)
    assert five.run() == 0
    expected = five.view(five.report())
    assert expected
    for name, rows in (("affaires", deals), ("factures", invoices), ("paiements", payments)):
        Path("client", f"{name}.csv").unlink()
        book(Path("client", f"{name}.xlsx"), {"Lisez-moi": [["titre"]], "Données": [["Export"], *as_numbers(rows)]})
    assert five.run() == 0
    assert five.view(five.report()) == expected


@pytest.mark.parametrize(
    ("sheets", "options", "text"),
    [
        (lambda rows: {"A": rows, "B": rows}, {}, "plusieurs feuilles ont"),
        (lambda _: {"A": [["x"]], "B": [["y"]]}, {}, "aucune feuille n'a"),
        (lambda _: {"A": [["x"]]}, {}, "colonne(s) manquante(s)"),
        (lambda _: {"A": []}, {}, "le fichier est vide"),
        (lambda rows: {"A": rows[:1]}, {}, "aucune ligne"),
        (lambda rows: {"A": [rows[0], [BAD, *rows[1][1:]]]}, {}, "erreur Excel"),
        (lambda rows: {"A": [*rows, [Cell("F-9", struck=True)]]}, {}, "texte barré"),
        (lambda rows: {"A": [*rows, rows[1]]}, {"merges": ["C2:C3"]}, "cellules fusionnées"),
        (
            lambda rows: {"A": [*rows, [*rows[1][:3], "25/11/2026", *rows[1][4:]]]},
            {},
            "Excel a pu inverser jour et mois",
        ),
        (lambda rows: {"A": rows}, {"replace": {SHEET: None}}, "abîmé"),
    ],
)
def test_a_workbook_that_cannot_be_used(client, sheets, options, text):
    five.small()
    Path("client/factures.csv").unlink()
    rows = as_numbers([five.invoice(debut_periode="10/11/2026")])
    book(Path("client/factures.xlsx"), sheets(rows), **options)
    assert five.run() == 1
    assert any(file == "factures.xlsx" and text in why for file, _, _, why in five.problems())


def test_hidden_lines_are_announced_for_the_five_files(client, capsys):
    five.small()
    Path("client/factures.csv").unlink()
    rows = as_numbers([five.invoice()])
    book(Path("client/factures.xlsx"), {"A": rows, "Ancien": rows}, hidden_rows=[2], hidden=["Ancien"])
    assert five.run() == 0
    assert "1 ligne(s) masquée(s)" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["factures.xlsx", "billing_invoices.xlsx"])
def test_a_file_in_both_formats_is_refused(client, name):
    five.small()
    book(Path("client", name), {"A": [["x"]]})
    assert five.run() == 1
    assert any("gardez-en un seul" in row[3] for row in five.problems())


def test_an_old_workbook_says_what_to_do(client):
    five.small()
    Path("client/factures.csv").rename("client/factures.xls")
    assert five.run() == 1
    assert any("factures.xls : ancien format" in row[3] for row in five.problems())


# ---- Citations on a long list of invoices --------------------------------------------------------------


def one_by_one(label, numbers):
    """The rule itself, with every number tried on the label."""
    text = label.casefold()
    return [
        key
        for key in numbers
        if (len(key) >= 4 or any(ch.isalpha() for ch in key))
        and re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text)
    ]


def test_cited_numbers_are_the_same_as_when_each_is_tried():
    chance = random.Random(3)
    alphabet = ["fac", "-", "1", "12", "2026", " ", "/", ".", "é", "#", "a"]

    def text(size):
        return "".join(chance.choice(alphabet) for _ in range(chance.randint(1, size)))

    cited = 0
    for _ in range(3000):
        numbers = list(dict.fromkeys(filter(None, (text(4).strip() for _ in range(6)))))
        label = text(4).join(chance.choice([text(3), *numbers]) for _ in range(4))
        found = Numbers(numbers).cited(label)
        assert found == one_by_one(label, numbers), (label, numbers)
        cited += len(found)
    assert cited > 1000


def test_a_label_is_compared_with_its_own_words_only():
    numbers = Numbers(f"fac-{i}" for i in range(50_000))
    assert numbers.cited("VIR FAC-17 et FAC-4") == ["fac-4", "fac-17"]
    assert max(map(len, numbers.keys.values())) == 1
