"""The installed application in a real browser: the journey of docs/local-app.md, its keyboard and its widths."""

# ruff: noqa: S101
from __future__ import annotations

import csv
import re
import sys
import threading
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from local_app import server as serving  # noqa: E402
from local_app.gate import EXAMPLE, Gate  # noqa: E402
from local_app.server import Server  # noqa: E402
from local_app.settings import Settings  # noqa: E402

AXE = Path(__file__).parent / "node_modules" / "axe-core" / "axe.min.js"
SCREENS = ["a-traiter", "constats", "tableaux", "reglages"]
HOSTILE = '<img src=x onerror="document.title=1"> Élan'


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """The fictional company, with one unknown header and one hostile customer name."""
    path = tmp_path / "Mes comptes"
    path.mkdir()
    for source in EXAMPLE.glob("*.csv"):
        with source.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))
        if source.stem == "paiements":
            rows[0][rows[0].index("Crédit")] = "Somme"
        write(
            path / f"export-{source.name}",
            [[re.sub(r"(?i)ciments ngodi \(fictif\)", lambda _: HOSTILE, c) for c in r] for r in rows],
        )
    return path


def write(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)


@pytest.fixture
def app(tmp_path: Path, folder: Path, monkeypatch: Any) -> Iterator[Server]:
    monkeypatch.setattr(serving, "LOOK_EVERY", 0.05)
    gate = Gate(Settings(tmp_path / "reglages.json"), lambda: date(2026, 11, 30))
    server = Server(gate, choose=lambda: str(folder))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    yield server
    server.stop()
    thread.join(10)


@pytest.fixture
def result(page: Any, app: Server) -> Any:
    page.goto(app.address)
    page.click("text=Choisir le dossier")
    page.wait_for_selector("text=Gate a bien compris")
    assert page.locator(".need.miss").count() == 0
    assert page.locator(".need .fresh").count() == 1  # the header it did not know
    page.click("text=Lancer le contrôle")
    page.wait_for_selector(".decide")
    return page


def test_from_a_folder_to_a_finding(result: Any, app: Server) -> None:
    page = result
    assert app.key not in page.url
    assert page.inner_text("h2") == "22 points à traiter"
    page.click(".cause >> nth=0")
    page.wait_for_selector(".reg")
    assert page.inner_text(".det-h h3") == HOSTILE  # a name is text, whatever it holds
    assert page.title() == "Constats · Gate"
    assert "export-contrats.csv ligne" in page.inner_text(".src")
    page.fill("#recherche", "bonapriso")
    assert page.locator(".ri").count() == 2
    assert page.evaluate("document.activeElement.id") == "recherche"
    page.fill("#recherche", "rien de tel")
    assert "Aucun constat" in page.inner_text(".reg-d")
    assert page.errors == []


def test_fcfa_is_asked_once_for_the_three_tables(page: Any, app: Server, folder: Path) -> None:
    for path in folder.iterdir():
        path.write_text(path.read_text(encoding="utf-8").replace(";XAF;", ";FCFA;"), "utf-8")
    page.goto(app.address)
    page.click("text=Choisir le dossier")
    page.wait_for_selector("text=Il manque une information")
    assert page.locator(".need.miss").count() == 3
    assert "Vos lignes disent FCFA" in page.inner_text("main")
    page.get_by_label("Devise").first.select_option(label="XAF pour toutes les lignes")
    assert page.locator(".need.miss").count() == 0
    assert "Gate a bien compris" in page.inner_text("h2")
    page.click("text=Lancer le contrôle")
    page.wait_for_selector(".causes")
    assert page.errors == []


def test_what_was_recognised_is_folded_and_can_be_changed(page: Any, app: Server) -> None:
    page.goto(app.address)
    page.click("text=Choisir le dossier")
    page.wait_for_selector("text=Gate a bien compris")
    assert page.locator(".need:visible").count() == 1
    page.click("summary >> nth=0")
    assert page.locator(".need:visible").count() == 9


def test_a_threshold_and_a_mistake_in_the_settings(result: Any) -> None:
    page = result
    page.click("nav >> text=Réglages")
    page.fill("#seuil-XAF", "abc")
    page.click("main >> text=Enregistrer")
    page.wait_for_selector("#alert:not([hidden])")
    assert "Seuil en XAF" in page.inner_text("#alert")
    assert page.input_value("#seuil-XAF") == "abc"
    page.fill("#seuil-XAF", "1 000 000")
    page.click("main >> text=Enregistrer")
    page.wait_for_selector("text=sous votre seuil")
    assert page.is_hidden("#alert")
    assert page.errors == []


def test_a_changed_file_shows_by_itself(result: Any, folder: Path) -> None:
    page = result
    path = folder / "export-contrats.csv"
    path.write_text(
        path.read_text(encoding="utf-8").replace("à date;01/01/2026;;400 000", "à date;01/01/2026;;450 000"), "utf-8"
    )
    page.wait_for_selector("text=Depuis la lecture précédente", timeout=10_000)
    assert page.locator("text=1 nouveau").count() >= 1


def test_what_is_being_typed_is_not_taken_away(result: Any, folder: Path, app: Server) -> None:
    page = result
    page.click("nav >> text=Réglages")
    page.fill("#delai", "12")
    version = app.gate.version
    path = folder / "export-contrats.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", "utf-8")
    page.wait_for_timeout(3000)
    assert app.gate.version > version
    assert page.input_value("#delai") == "12"


def test_reload_keeps_the_page_and_another_tab_has_no_data(result: Any, app: Server) -> None:
    page = result
    page.reload()
    page.wait_for_selector(".decide")
    stranger = page.context.browser.new_context().new_page()
    stranger.goto(f"http://{app.host}/")
    stranger.wait_for_selector("text=Gate est fermé")
    assert "points à traiter" not in stranger.inner_text("body")
    stranger.context.close()


def test_leaving(result: Any) -> None:
    page = result
    page.click("text=Changer de dossier")
    page.wait_for_selector("text=Dossiers déjà ouverts")
    page.click("text=Voir l'exemple inventé")
    page.wait_for_selector(".decide")
    assert "données fictives" in page.inner_text("#run")
    page.click("text=Quitter Gate")
    page.wait_for_selector("text=Vous pouvez fermer cet onglet")
    assert "points" not in page.inner_text("main")


def test_the_list_to_save(result: Any) -> None:
    with result.expect_download() as saved:
        result.click("text=Enregistrer la liste")
    assert saved.value.suggested_filename == "gate-2026-11-30.csv"
    assert len(Path(saved.value.path()).read_text(encoding="utf-8-sig").splitlines()) == 23


def test_the_keyboard_is_enough(result: Any) -> None:
    page = result
    page.click("nav >> text=Constats")
    page.wait_for_function("() => document.activeElement.id === 'main'")
    page.locator(".ri >> nth=0").focus()
    page.keyboard.press("ArrowDown")
    assert page.locator(".ri >> nth=1").get_attribute("aria-current") == "true"
    assert page.inner_text(".det-h h3") == page.inner_text(".ri >> nth=1 >> b")
    page.go_back()
    page.wait_for_selector(".decide")


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_every_screen_fits_and_passes_axe(result: Any, width: int) -> None:
    page = result
    page.set_viewport_size({"width": width, "height": 800})
    page.evaluate("document.fonts.ready")
    page.evaluate(AXE.read_text(encoding="utf-8"))
    for screen in SCREENS:
        page.evaluate("s => { location.hash = s; }", screen)
        page.wait_for_function(
            "t => document.querySelector('#nav [aria-current=page]')?.textContent.startsWith(t)",
            arg={"a-traiter": "À traiter", "constats": "Constats", "tableaux": "Vos", "reglages": "Rég"}[screen],
        )
        assert page.evaluate("document.documentElement.scrollWidth") <= width, screen
        check(page, screen)
    page.click("text=Changer de dossier")
    page.wait_for_selector("text=Dossiers déjà ouverts")
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    check(page, "accueil")
    assert page.errors == []


def check(page: Any, screen: str) -> None:
    found = page.evaluate("""async () => {
        const a = await axe.run(document, {runOnly: {type: 'tag', values:
            ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}, resultTypes: ['violations']});
        return a.violations.map(v => [v.id, v.nodes.length, v.nodes[0].target, v.nodes[0].failureSummary]);
    }""")
    assert found == [], f"{screen}: {found}"
