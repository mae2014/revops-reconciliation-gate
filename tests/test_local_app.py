"""The installed application: docs/local-app.md, rule by rule. The page itself is tested in tests_browser/."""

import csv
import http.client
import io
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

import pytest

from local_app import __main__ as entry
from local_app import findings, install, system
from local_app import server as serving
from local_app.gate import EXAMPLE, EXAMPLE_DAY, Gate, RefusedError
from local_app.server import KEY, Server
from local_app.settings import FolderChoices, Settings
from onboarding import ledgers
from onboarding.tables import CONTRACTS, INVOICES, NEEDED, RECEIPTS
from rrg_workspace.__main__ import report, shown
from rrg_workspace.money import Money
from tests.conftest import ROOT
from tests.test_excel import OTHER, three
from tests.xlsx_files import book

TODAY = date(2026, 11, 30)


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "Mes comptes"
    path.mkdir()
    return path


@pytest.fixture
def gate(tmp_path):
    return Gate(Settings(tmp_path / "memoire" / "reglages.json"), lambda: TODAY)


def late():
    """Two customers: one never invoiced, one late to pay."""
    return three(
        ({}, {**OTHER, "Montant HT": "70000"}),
        ({"HT": "1000", "TVA": "0"},),
        ({"Crédit": "400"},),
    )


def picks(view):
    return {t["role"]: dict(t["choix"]) for t in view["tableaux"]}


def opened(gate, folder):
    """The journey up to the first result."""
    gate.open_folder(str(folder))
    gate.look()
    assert gate.view["etape"] == "tableaux"
    gate.confirm(picks(gate.view))
    gate.look()
    return gate.view


def found(view):
    return {c["cle"]: (c["nombre"], c["totaux"]) for c in view["causes"]}


# ---- The result is the one of the command line ---------------------------------------------------------


def test_the_example_says_exactly_what_the_command_says(gate):
    gate.open_example()
    gate.look()
    view = gate.view
    assert view["dossier"]["exemple"] is True
    assert view["dossier"]["chemin"] == ""
    records = ledgers.read(EXAMPLE, EXAMPLE_DAY, None, 5).records
    text = report(records, EXAMPLE_DAY)
    lines = [line for c in view["causes"] for line in c["lignes"]]
    assert len(lines) == 22
    for line in lines:
        key = line["titre"] if not line["titre"].startswith("Paiement du") else line["sources"][0][1]
        assert f"  {key}  {line['client']} : {line['montant'] or 'sans montant'}" in text
    for title, count, total in re.findall(r"^(\S.*?) : (\d+) \((.*)\)$", text, re.M):
        mine = [c for c in view["causes"] if c["famille"] == title]
        assert sum(c["nombre"] for c in mine) == int(count)
        amounts = [line["montant"] for c in mine for line in c["lignes"] if line["montant"]]
        assert add(amounts) == total
    assert text.count("\n  ") - text.count("\n      ") == len(lines)


def add(amounts):
    sums = {}
    for amount in amounts:
        value, code = amount.rsplit(" ", 1)
        value = Money.from_text(value.replace(" ", "").replace(",", "."), code)
        sums[code] = sums[code].add(value) if code in sums else value
    return " · ".join(shown(sums[code]) for code in sorted(sums))


def test_the_largest_amounts_come_first(gate):
    gate.open_example()
    gate.look()
    never = next(c for c in gate.view["causes"] if c["cle"] == "underbilled.never_invoiced")
    assert [line["montant"] for line in never["lignes"]] == ["4 800 000 XAF", "600 000 XAF", "600 000 XAF"]


def test_every_finding_says_where_to_check_it(gate):
    gate.open_example()
    gate.look()
    for c in gate.view["causes"]:
        for line in c["lignes"]:
            assert line["faits"]
            assert line["sources"]
            assert all(re.search(r"\.csv ligne \d+$", place) for _, place in line["sources"]), line


# ---- Columns, confirmed once ---------------------------------------------------------------------------


def test_nothing_is_controlled_before_the_columns_are_confirmed(gate, folder):
    book(folder / "a.xlsx", late())
    gate.open_folder(str(folder))
    gate.look()
    view = gate.view
    assert view["etape"] == "tableaux"
    assert view["refus"] == []
    assert "causes" not in view
    bank = next(t for t in view["tableaux"] if t["role"] == RECEIPTS)
    assert bank["place"] == "a.xlsx, feuille « Banque »"
    credit = next(h for h in bank["entetes"] if h["position"] == bank["choix"]["amount"])
    assert (credit["titre"], credit["exemples"]) == ("Crédit", ["400"])
    with pytest.raises(RefusedError):
        gate.listing()
    gate.confirm(picks(view))
    gate.look()
    assert found(gate.view) == {
        "underbilled.never_invoiced": (1, ["70 000 XAF"]),
        "remind.partly_paid": (1, ["600 XAF"]),
    }


def test_an_unknown_header_is_chosen_once_and_kept(gate, folder, tmp_path):
    sheets = late()
    sheets["Banque"][0][3] = "Somme"
    book(folder / "a.xlsx", sheets)
    gate.open_folder(str(folder))
    gate.look()
    bank = next(t for t in gate.view["tableaux"] if t["role"] == RECEIPTS)
    assert bank["reconnu"] is False
    assert "amount" not in bank["choix"]
    given = picks(gate.view)
    given[RECEIPTS]["amount"] = next(h["position"] for h in bank["entetes"] if h["titre"] == "Somme")
    gate.confirm(given)
    gate.look()
    assert found(gate.view)["remind.partly_paid"] == (1, ["600 XAF"])
    later = Gate(Settings.load(tmp_path / "memoire" / "reglages.json"), lambda: TODAY)
    later.look()
    assert found(later.view) == found(gate.view)


def test_another_column_can_replace_the_one_recognised(gate, folder):
    sheets = late()
    sheets["Banque"][0].append("Net reçu")
    sheets["Banque"][1].append("900")
    book(folder / "a.xlsx", sheets)
    view = opened(gate, folder)
    assert found(view)["remind.partly_paid"] == (1, ["600 XAF"])
    given = picks(view)
    bank = next(t for t in view["tableaux"] if t["role"] == RECEIPTS)
    given[RECEIPTS]["amount"] = next(h["position"] for h in bank["entetes"] if h["titre"] == "Net reçu")
    gate.confirm(given)
    gate.look()
    assert found(gate.view)["remind.partly_paid"] == (1, ["100 XAF"])
    gate.confirm(picks(view))  # and back
    gate.look()
    assert found(gate.view)["remind.partly_paid"] == (1, ["600 XAF"])
    assert gate.choices.columns[RECEIPTS] == {}


def test_a_changed_header_or_table_is_confirmed_again(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    sheets = late()
    sheets["Banque"][0][3] = "Montant reçu"  # recognised, but not what was confirmed
    book(folder / "a.xlsx", sheets)
    gate.look()
    gate.look()
    assert gate.view["etape"] == "tableaux"
    gate.confirm(picks(gate.view))
    gate.look()
    assert gate.view["etape"] == "resultat"
    (folder / "a.xlsx").rename(folder / "b.xlsx")
    gate.look()
    gate.look()
    assert gate.view["etape"] == "tableaux"


def test_a_table_with_no_known_header_can_still_be_chosen(gate, folder):
    sheets = late()
    names = [f"col{i}" for i in range(len(sheets["Banque"][0]))]
    known, sheets["Banque"][0] = sheets["Banque"][0], names
    sheets["Banque"].insert(0, ["Relevé de la banque"])
    book(folder / "a.xlsx", sheets)
    gate.open_folder(str(folder))
    gate.look()
    bank = next(t for t in gate.view["tableaux"] if t["role"] == RECEIPTS)
    assert [h["titre"] for h in bank["entetes"]] == names
    labels = {labels[0]: column for column, labels in NEEDED[RECEIPTS].items()}
    gate.confirm({RECEIPTS: {labels[name]: str(i) for i, name in enumerate(known) if name in labels}})
    gate.look()
    assert gate.view["refus"] == []
    gate.confirm(picks(gate.view))
    gate.look()
    assert found(gate.view)["remind.partly_paid"] == (1, ["600 XAF"])


@pytest.mark.parametrize(
    ("given", "text"),
    [
        ({"x": {}}, "tableau inconnu"),
        ({RECEIPTS: {"x": "0"}}, "colonne inconnue"),
        ({RECEIPTS: {"amount": "99"}}, "colonne inconnue"),
        ({RECEIPTS: {"amount": "-1"}}, "colonne inconnue"),
        ({RECEIPTS: {"amount": "0", "date": "0"}}, "choisie deux fois"),
    ],
)
def test_an_impossible_choice_changes_nothing(gate, folder, given, text):
    book(folder / "a.xlsx", late())
    before = opened(gate, folder)
    with pytest.raises(RefusedError, match=text):
        gate.confirm(given)
    gate.look()
    assert gate.view == before


def test_two_headers_with_one_name_cannot_be_told_apart(gate, folder):
    sheets = late()
    sheets["Banque"][0][3] = "Somme"
    sheets["Banque"][0].append("SOMME")
    sheets["Banque"][1].append("1")
    book(folder / "a.xlsx", sheets)
    gate.open_folder(str(folder))
    gate.look()
    given = picks(gate.view)
    given[RECEIPTS]["amount"] = "3"
    with pytest.raises(RefusedError, match="deux colonnes s'appellent"):
        gate.confirm(given)


def test_a_missing_table_is_said_plainly(gate, folder):
    book(folder / "a.xlsx", {"Notes": [["à faire"]]})
    gate.open_folder(str(folder))
    gate.look()
    assert [t["place"] for t in gate.view["tableaux"]] == ["", "", ""]
    assert all("tableau introuvable" in p["texte"] for p in gate.view["refus"])
    with pytest.raises(RefusedError, match="n'est plus là"):
        gate.confirm({CONTRACTS: {}})


# ---- Following the files -------------------------------------------------------------------------------


def test_a_changed_file_is_read_once_it_has_settled(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    version = gate.version
    gate.look()
    assert gate.version == version  # nothing changed, nothing is read or sent again
    sheets = late()
    sheets["Banque"][1][3] = "1000"
    sheets["Nos contrats"].append(["K3", "Tiers", "à la livraison", "15/09/2026", "BL-3", "500", "XAF", ""])
    book(folder / "a.xlsx", sheets)
    gate.look()
    assert gate.version == version  # the file may still be being written
    gate.look()
    view = gate.view
    assert (view["nouveaux"], view["partis"]) == (1, 1)
    never = next(c for c in view["causes"] if c["cle"] == "underbilled.never_invoiced")
    assert {line["client"]: line["nouveau"] for line in never["lignes"]} == {"Autre": False, "Tiers": True}


def test_new_choices_are_not_news_from_the_files(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    gate.set_up("2026-09-01", None, "5", {})
    gate.look()
    assert (gate.view["nouveaux"], gate.view["partis"]) == (0, 0)
    assert gate.view["causes"] == []
    gate.set_up("", None, "5", {})
    gate.look()
    assert gate.view["nouveaux"] == 0
    assert len(gate.view["causes"]) == 2


def test_news_survive_a_reading_that_was_blocked(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    (folder / "a.xlsx").write_bytes(b"PK half a file")
    gate.look()
    gate.look()
    assert gate.view["etape"] == "tableaux"
    sheets = late()
    sheets["Banque"][1][3] = "1000"
    book(folder / "a.xlsx", sheets)
    gate.look()
    gate.look()
    assert (gate.view["nouveaux"], gate.view["partis"]) == (0, 1)


def test_news_survive_a_control_that_was_blocked(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    sheets = late()
    for row in sheets["Nos contrats"][1:]:
        row[2] = "un jour"
    book(folder / "a.xlsx", sheets)
    gate.look()
    gate.look()
    assert gate.view["etape"] == "bloque"
    book(folder / "a.xlsx", late())
    gate.look()
    gate.look()
    assert (gate.view["etape"], gate.view["nouveaux"], gate.view["partis"]) == ("resultat", 0, 0)


def test_midnight_is_a_change(folder, tmp_path):
    days = [date(2026, 10, 1)]
    gate = Gate(Settings(tmp_path / "r.json"), lambda: days[0])
    book(folder / "a.xlsx", late())
    assert "remind.partly_paid" not in found(opened(gate, folder))  # due on 16 October
    days[0] = date(2026, 10, 17)
    gate.look()
    assert "remind.partly_paid" in found(gate.view)
    assert gate.view["nouveaux"] == 1


def test_a_closed_or_vanished_folder_heals_by_itself(gate, folder, monkeypatch):
    book(folder / "a.xlsx", late())
    good = opened(gate, folder)
    away = folder.rename(folder.with_name("ailleurs"))
    gate.look()
    assert gate.view["etape"] == "erreur"
    assert "n'est plus accessible" in gate.view["message"]
    away.rename(folder)
    gate.look()
    gate.look()
    assert found(gate.view) == found(good)

    def closed(_):
        raise PermissionError

    monkeypatch.setattr("local_app.gate.files", closed)
    gate.look()
    assert "Fermez-le dans Excel" in gate.view["message"]


def test_an_unexpected_error_never_shows_a_value(gate, folder, monkeypatch):
    book(folder / "a.xlsx", late())

    def broken(*_):
        raise KeyError("Garage Élan")

    monkeypatch.setattr("local_app.gate.survey", broken)
    gate.open_folder(str(folder))
    gate.look()
    assert gate.view == {"etape": "erreur", "message": "Erreur inattendue (KeyError)."}


def test_a_folder_with_everything_in_it_is_refused(gate, folder):
    for i in range(201):
        (folder / f"{i}.csv").touch()
    gate.open_folder(str(folder))
    gate.look()
    assert "201 tableaux" in gate.view["message"]


def test_the_files_are_never_touched(gate, folder):
    path = book(folder / "a.xlsx", late())
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    opened(gate, folder)
    gate.read_again()
    gate.look()
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    assert list(folder.iterdir()) == [path]


# ---- Threshold, causes, list ---------------------------------------------------------------------------


def test_a_threshold_hides_lines_never_totals(gate, monkeypatch):
    gate.open_example()
    gate.look()
    whole = found(gate.view)
    figures = gate.view["chiffres"]
    monkeypatch.setattr("local_app.gate.ledgers.read", None)  # nothing is read again for a threshold
    gate.set_up(EXAMPLE_DAY.isoformat(), None, "5", {"XAF": "1 200 000", "EUR": ""})
    gate.look()
    view = gate.view
    assert found(view) == whole
    assert view["chiffres"] == figures
    never = next(c for c in view["causes"] if c["cle"] == "underbilled.never_invoiced")
    assert (never["nombre"], never["au_dessus"]) == (3, 1)
    assert never["sous_seuil"] == {"nombre": 2, "totaux": ["1 200 000 XAF"]}
    assert [line["montant"] for line in never["lignes"]] == ["4 800 000 XAF"]
    assert all(c["nombre"] == c["au_dessus"] + c["sous_seuil"]["nombre"] for c in view["causes"])
    # No amount is never small, and a currency without a threshold is shown whole.
    assert all(c["au_dessus"] == c["nombre"] for c in view["causes"] if not c["totaux"])
    assert any("EUR" in (line["montant"] or "") for c in view["causes"] for line in c["lignes"])


def test_an_amount_equal_to_the_threshold_is_shown(gate):
    gate.open_example()
    gate.set_up(EXAMPLE_DAY.isoformat(), None, "5", {"XAF": "600000"})
    gate.look()
    never = next(c for c in gate.view["causes"] if c["cle"] == "underbilled.never_invoiced")
    assert never["au_dessus"] == 3


@pytest.mark.parametrize(
    ("given", "text"),
    [
        (("", "x", "5", {}), "ordre"),
        (("", None, "-1", {}), "délai"),
        (("", None, "1000", {}), "délai"),
        (("2026-02-30", None, "5", {}), "date"),
        (("", None, "5", {"CHF": "1"}), "devise"),
        (("", None, "5", {"XAF": "abc"}), "seuil en XAF"),
        (("", None, "5", {"EUR": "1.234"}), "deux lectures possibles"),
        (("", None, "5", {"XAF": "-5"}), "positif"),
    ],
)
def test_impossible_settings_are_refused_and_not_kept(gate, folder, given, text):
    gate.open_folder(str(folder))
    with pytest.raises(RefusedError, match=text):
        gate.set_up(*given)
    assert gate.choices == FolderChoices()


def test_long_lists_are_cut_on_screen_not_in_the_list_to_save(gate, monkeypatch):
    monkeypatch.setattr(findings, "MAX_SENT", 1)
    gate.open_example()
    gate.look()
    never = next(c for c in gate.view["causes"] if c["cle"] == "underbilled.never_invoiced")
    assert (len(never["lignes"]), never["au_dessus"]) == (1, 3)
    rows = list(csv.reader(io.StringIO(gate.listing().removeprefix("\ufeff")), delimiter=";"))
    assert len(rows) == 23
    assert {len(row) for row in rows} == {8}
    assert ["4800000", "XAF"] in [row[5:7] for row in rows]


def test_the_list_never_runs_a_formula(gate, folder):
    sheets = late()
    sheets["Nos contrats"][2][1] = '=HYPERLINK("x")'
    book(folder / "a.xlsx", sheets)
    opened(gate, folder)
    assert "'=HYPERLINK" in gate.listing()
    assert not re.search(r'(^|;)"?[=+@]', gate.listing(), re.M)


def test_a_partial_control_says_what_is_left_out(gate, folder):
    sheets = late()
    sheets["Facturation"][1][4] = "mille"
    book(folder / "a.xlsx", sheets)
    view = opened(gate, folder)
    assert view["nombre_a_corriger"] == 1
    fix = view["a_corriger"][0]
    assert (fix["ligne"], fix["colonne"]) == (2, "HT")
    assert "mille" not in json.dumps(fix)
    assert view["partiel"]["out"] == ["Garage Élan"]
    assert found(view) == {"underbilled.never_invoiced": (1, ["70 000 XAF"])}


def test_a_blocked_control_shows_no_figure(gate, folder):
    sheets = three(contracts=({"Facturable": "un jour"},))
    book(folder / "a.xlsx", sheets)
    view = opened(gate, folder)
    assert view["etape"] == "bloque"
    assert "causes" not in view
    assert view["a_corriger"][0]["colonne"] == "Facturable"


def test_the_date_question_points_to_the_settings(gate, folder):
    rows = {"Date": "05/09/2026", "Échéance": "06/10/2026"}
    book(folder / "a.xlsx", three(invoices=(rows,)))
    view = opened(gate, folder)
    assert any("choisissez l'ordre des dates dans les réglages" in p["texte"] for p in view["a_corriger"])
    gate.set_up("", "jma", "5", {})
    gate.look()
    assert gate.view["etape"] == "resultat"
    assert gate.view["nombre_a_corriger"] == 0


# ---- What is remembered --------------------------------------------------------------------------------


def test_the_settings_hold_choices_and_no_finding(gate, folder, tmp_path):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    gate.set_up("2026-11-30", None, "7", {"XAF": "50 000"})
    gate.look()
    path = tmp_path / "memoire" / "reglages.json"
    text = path.read_text(encoding="utf-8")
    for secret in ("Garage", "Autre", "FAC-1", "K1", "70000", "70 000"):
        assert secret not in text
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    again = Settings.load(path)
    assert again == gate.settings
    assert again.choices.limits == {"XAF": "50000"}


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        '{"version": 2}',
        '{"version": 1, "folder": "/x", "folders": {}}',
        '{"version": 1, "folder": null, "folders": {"/x": {"autre": 1}}}',
        '{"version": 1, "folder": null, "folders": {"/x": {"delay": "5"}}}',
        '{"version": 1, "folder": null, "folders": {"/x": {"limits": {"XAF": 5}}}}',
        '{"version": 1, "folder": null, "folders": {"/x": {"confirmed": {"a": [1]}}}}',
    ],
)
def test_damaged_settings_are_set_aside(tmp_path, text):
    path = tmp_path / "reglages.json"
    path.write_text(text, encoding="utf-8")
    assert Settings.load(path) == Settings(path)
    assert (tmp_path / "reglages.abime.json").read_text(encoding="utf-8") == text
    assert not path.exists()


def test_a_failed_write_leaves_the_old_settings(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "r.json")
    settings.save()
    before = settings.path.read_text()

    def full(*_):
        raise OSError

    monkeypatch.setattr(Path, "replace", full)
    settings.folders["/x"] = FolderChoices()
    with pytest.raises(OSError):  # noqa: PT011 - the class is the point
        settings.save()
    assert settings.path.read_text() == before
    assert len(list(tmp_path.iterdir())) == 1


def test_leaving_a_folder_leaves_nothing_on_screen(gate, folder):
    book(folder / "a.xlsx", late())
    opened(gate, folder)
    gate.open_example()
    assert gate.view == {"etape": "vide"}
    gate.look()
    gate.close_folder()  # back from the example to one's own folder
    gate.look()
    assert gate.view["dossier"]["nom"] == "Mes comptes"
    gate.close_folder()
    gate.look()
    assert gate.view == {"etape": "vide", "recents": [str(folder.resolve())]}
    with pytest.raises(RefusedError, match="choisissez d'abord"):
        gate.confirm({})


@pytest.mark.parametrize("raw", ["", "  ", "relatif", "/n/existe/pas"])
def test_only_a_real_folder_is_opened(gate, raw):
    with pytest.raises(RefusedError):
        gate.open_folder(raw)


# ---- The server ----------------------------------------------------------------------------------------


@pytest.fixture
def server(gate, monkeypatch):
    monkeypatch.setattr(serving, "LOOK_EVERY", 0.02)
    running = Server(gate, choose=lambda: "")
    thread = threading.Thread(target=running.run)
    thread.start()
    yield running
    running.stop()
    thread.join(10)
    assert not thread.is_alive()


def talk(server, method, path, body=None, **headers):
    line = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    given = {KEY: server.key, **{k.replace("_", "-"): v for k, v in headers.items()}}
    sent = body if isinstance(body, str | bytes | None) else json.dumps(body)
    line.request(method, path, body=sent, headers={k: v for k, v in given.items() if v is not None})
    answer = line.getresponse()
    content = answer.read()
    line.close()
    return answer, content


def wait(server, stage):
    for _ in range(500):
        document = json.loads(talk(server, "GET", "/api/etat")[1])
        if document["etape"] == stage and not document["occupe"]:
            return document
        time.sleep(0.02)
    raise AssertionError(f"never reached {stage}: {document}")


def test_the_journey_over_the_network_interface(server, folder):
    book(folder / "a.xlsx", late())
    wait(server, "vide")
    server.choose = lambda: str(folder)
    assert talk(server, "POST", "/api/choisir", {})[0].status == 200
    view = wait(server, "tableaux")
    assert talk(server, "POST", "/api/colonnes", {"tableaux": picks(view)})[0].status == 200
    view = wait(server, "resultat")
    brief = json.loads(talk(server, "GET", f"/api/etat?vu={view['version']}")[1])
    assert brief == {"version": view["version"], "occupe": False}
    settings = {"date": "", "ordre": "", "delai": "5", "seuils": {"XAF": "1000"}}
    assert talk(server, "POST", "/api/reglages", settings)[0].status == 200
    answer, listing = talk(server, "GET", "/api/liste.csv")
    assert answer.status == 200
    assert listing.startswith(b"\xef\xbb\xbf")
    for path in ("/api/relire", "/api/exemple", "/api/fermer"):
        assert talk(server, "POST", path, {})[0].status == 200


@pytest.mark.parametrize("path", ["/api/etat", "/api/liste.csv", "/api/rien"])
def test_no_data_without_the_key(server, path):
    for key in (None, "", "x", server.key[:-1], server.key + "x", "é"):
        value = key.encode() if key else key
        answer, body = talk(server, "GET", path, **{KEY: value})
        assert answer.status == 401
        assert json.loads(body) == {"erreur": "clé absente"}


def test_no_action_without_the_key_or_from_another_page(server, gate):
    version = gate.version
    assert talk(server, "POST", "/api/exemple", {}, **{KEY: None})[0].status == 401
    for origin in ("https://exemple.invalid", "null", f"http://localhost:{server.server_address[1]}"):
        assert talk(server, "POST", "/api/exemple", {}, Origin=origin)[0].status == 403
    assert not gate.example
    assert gate.version - version <= 1  # the first look at most


@pytest.mark.parametrize("host", ["exemple.invalid", "localhost", "127.0.0.1"])
def test_another_name_for_this_computer_is_refused(server, host):
    for method, path in (("GET", "/"), ("GET", "/api/etat"), ("POST", "/api/exemple")):
        assert talk(server, method, path, "{}", Host=host)[0].status == 403


def test_it_listens_on_this_computer_only(server):
    assert server.server_address[0] == "127.0.0.1"
    assert server.address.partition("#")[2] == f"cle={server.key}"
    assert len(server.key) >= 43


def test_every_answer_has_the_safety_headers(server):
    public = (ROOT / "ui" / "vercel.json").read_text(encoding="utf-8")
    for path in ("/", "/app.js", "/styles.css", "/api/etat", "/../README.md", "/fonts/Geist.woff2"):
        answer, _ = talk(server, "GET", path)
        policy = answer.getheader("Content-Security-Policy")
        assert policy in public
        assert answer.getheader("Cache-Control") == "no-store"
        assert answer.getheader("X-Content-Type-Options") == "nosniff"
        assert answer.getheader("X-Frame-Options") == "DENY"
        assert answer.getheader("Server") == "Gate"


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("/api/reglages", "{", 400),
        ("/api/reglages", "[]", 400),
        ("/api/reglages", {"delai": 5}, 400),
        ("/api/reglages", {"delai": "5", "seuils": {"XAF": 5}}, 400),
        ("/api/reglages", {"delai": "x"}, 409),
        ("/api/colonnes", {"tableaux": []}, 400),
        ("/api/colonnes", {"tableaux": {INVOICES: []}}, 400),
        ("/api/dossier", {"chemin": "/n/existe/pas"}, 409),
        ("/api/dossier", "[" * 50_000, 400),
        ("/api/rien", {}, 404),
        ("/api/reglages", b"x" * (serving.MAX_BODY + 1), 413),
    ],
)
def test_a_wrong_request_is_refused_and_the_server_goes_on(server, path, body, status):
    assert talk(server, "POST", path, body)[0].status == status
    assert talk(server, "GET", "/")[0].status == 200


def test_no_file_outside_the_list_is_served(server):
    for path in ("/gate.py", "/../local_app/gate.py", "/%2e%2e/README.md", "/fonts/", "//etc/passwd"):
        assert talk(server, "GET", path)[0].status == 404


def test_the_folder_window(server):
    server.choose = lambda: None
    answer, body = talk(server, "POST", "/api/choisir", {})
    assert answer.status == 409
    assert "collez le chemin" in json.loads(body)["erreur"]
    with server.window:
        assert talk(server, "POST", "/api/choisir", {})[0].status == 409
    server.choose = lambda: ""  # closed without a choice
    assert talk(server, "POST", "/api/choisir", {})[0].status == 200


def test_it_stops_when_nobody_looks_any_more(gate, monkeypatch):
    monkeypatch.setattr(serving, "LOOK_EVERY", 0.01)
    monkeypatch.setattr(serving, "IDLE", 0.05)
    server = Server(gate)
    thread = threading.Thread(target=server.run)
    thread.start()
    thread.join(10)
    assert not thread.is_alive()


# ---- The program itself --------------------------------------------------------------------------------


def start(program, home):
    env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home), "APPDATA": str(home), "PYTHONUTF8": "1"}
    command = [sys.executable, "-B", "-m", "local_app", "--sans-navigateur"]
    return subprocess.Popen(command, cwd=program, env=env, stdout=subprocess.PIPE, text=True)  # noqa: S603


def reach(address, method, path):
    host, _, key = address.removeprefix("http://").strip().partition("/#cle=")
    line = http.client.HTTPConnection(host, timeout=10)
    line.request(method, path, body="{}" if method == "POST" else None, headers={KEY: key})
    answer = line.getresponse()
    return answer.status, answer.read()


def test_the_installed_copy_runs_alone_and_only_once(tmp_path):
    """Only the files the installer copies, in another place: nothing of the project is missing."""
    program = tmp_path / "programme"
    install._copy_program(program)
    first = start(program, tmp_path)
    try:
        address = first.stdout.readline()
        assert reach(address, "POST", "/api/exemple")[0] == 200
        for _ in range(200):
            view = json.loads(reach(address, "GET", "/api/etat")[1])
            if view.get("etape") == "resultat":
                break
            time.sleep(0.05)
        assert len(view["causes"]) > 10
        for path in serving.FILES:
            assert reach(address, "GET", path)[0] == 200
        second = start(program, tmp_path)  # the icon opened again
        assert second.wait(20) == 0
        assert second.stdout.read() == ""
        assert reach(address, "POST", "/api/quitter")[0] == 200
        assert first.wait(20) == 0
    finally:
        first.kill()
    assert not list(tmp_path.rglob("session.json"))
    assert not list(program.rglob("__pycache__"))


def test_launching_opens_the_page(tmp_path, monkeypatch):
    opened_pages = []
    monkeypatch.setattr(entry.webbrowser, "open", opened_pages.append)
    monkeypatch.setattr(Server, "run", lambda self: self.server_close())
    monkeypatch.setattr(system, "memory", lambda: tmp_path)
    assert entry.main([]) == 0
    assert opened_pages[0].startswith("http://127.0.0.1:")
    assert list(tmp_path.iterdir()) == []


def test_a_second_opening_shows_the_page_already_there(server, tmp_path, monkeypatch):
    opened_pages = []
    monkeypatch.setattr(entry.webbrowser, "open", opened_pages.append)
    monkeypatch.setattr(system, "memory", lambda: tmp_path)
    known = {"port": server.server_address[1], "cle": server.key}
    (tmp_path / "session.json").write_text(json.dumps(known), encoding="utf-8")
    assert entry.main([]) == 0
    assert opened_pages == [server.address]


def test_installing_on_a_mac(tmp_path):
    marked = tmp_path / "Applications" / "Reconciliation Gate.app" / "ancien.txt"
    marked.parent.mkdir(parents=True)
    marked.touch()
    text = install.install_mac(tmp_path, "/opt/py thon/bin/python3")
    place = tmp_path / "Applications" / "Reconciliation Gate.app"
    assert str(place.parent) in text
    assert list(place.parent.iterdir()) == [place]  # the old version left whole, nothing half done
    assert [p.name for p in place.iterdir()] == ["Contents"]
    about = plistlib.loads((place / "Contents" / "Info.plist").read_bytes())
    launcher = place / "Contents" / "MacOS" / about["CFBundleExecutable"]
    assert "python='/opt/py thon/bin/python3'" in launcher.read_text()
    assert (place / "Contents" / "Resources" / f"{about['CFBundleIconFile']}.icns").read_bytes()[:4] == b"icns"
    program = place / "Contents" / "Resources" / "programme"
    assert {p.name for p in program.iterdir()} == {name.split("/")[0] for name in install.PROGRAM}
    if os.name == "posix":
        assert os.access(launcher, os.X_OK)


@pytest.mark.skipif(shutil.which("bash") is None or os.name != "posix", reason="needs bash")
def test_the_mac_icon_starts_the_program_and_ends(tmp_path):
    install.install_mac(tmp_path, sys.executable)
    launcher = tmp_path / "Applications" / "Reconciliation Gate.app" / "Contents" / "MacOS" / "gate"
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path), "BROWSER": "true"}
    subprocess.run([str(launcher)], env=env, check=True, timeout=20)  # noqa: S603
    check = [sys.executable, str(ROOT / "tools" / "check_installed.py")]
    done = subprocess.run(check, env=env, capture_output=True, text=True, timeout=90, check=False)  # noqa: S603
    assert "22 findings on the example, stopped" in done.stdout, done.stderr


def test_installing_on_windows(tmp_path, monkeypatch):
    asked = {}

    def run(command, *, env, check):
        asked.update(env, script=command[-1])
        return subprocess.CompletedProcess(command, asked.get("code", 0))

    monkeypatch.setattr(install.subprocess, "run", run)
    python = tmp_path / "python.exe"
    (tmp_path / "pythonw.exe").touch()
    install.install_windows(tmp_path, str(python))
    program = Path(asked["GATE_PROGRAM"])
    assert program == tmp_path / "Programs" / "Reconciliation Gate"
    assert Path(asked["GATE_ICON"]).read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert asked["GATE_PYTHON"].endswith("pythonw.exe")
    assert str(tmp_path) not in asked["script"]  # a path never becomes part of a command
    asked["code"] = 1
    with pytest.raises(install.InstallError):
        install.install_windows(tmp_path, str(python))


@pytest.mark.parametrize(
    ("platform", "start_of_answer"),
    [("darwin", "Gate est"), ("win32", "Gate est"), ("linux", "Installation impossible")],
)
def test_the_install_command(platform, start_of_answer, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(system, "memory", lambda: tmp_path)
    monkeypatch.setattr(install, "install_mac", lambda *_: "Gate est installé")
    monkeypatch.setattr(install, "install_windows", lambda *_: "Gate est installé")
    entry.main(["installer"])
    captured = capsys.readouterr()
    assert (captured.out + captured.err).startswith(start_of_answer)


def test_an_install_that_cannot_write_says_so(monkeypatch):
    def full(*_):
        raise PermissionError

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(install, "install_mac", full)
    with pytest.raises(install.InstallError, match="PermissionError"):
        install.install()


@pytest.mark.parametrize(
    ("platform", "program", "kept"),
    [
        ("darwin", "osascript", "Library/Application Support/Reconciliation Gate"),
        ("win32", "powershell.exe", "Reconciliation Gate"),
    ],
)
def test_the_computer_s_own_window(platform, program, kept, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert system.memory() == tmp_path / kept
    seen = []

    def run(command, **_):
        seen.extend(command)
        return subprocess.CompletedProcess(command, 0, "/Mes comptes été/\n".encode())

    monkeypatch.setattr(system.subprocess, "run", run)
    assert system.choose_folder() == "/Mes comptes été/"
    assert seen[0].endswith(program)

    def missing(*_, **__):
        raise OSError

    monkeypatch.setattr(system.subprocess, "run", missing)
    assert system.choose_folder() is None


def test_without_a_window_the_path_is_asked(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert system.choose_folder() is None
    assert system.memory() == tmp_path / "reconciliation-gate"


def test_the_page_never_writes_html():
    script = (ROOT / "local_app" / "web" / "app.js").read_text(encoding="utf-8")
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "localStorage", "http"):
        assert sink not in script, sink
