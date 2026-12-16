"""F2 — report identification in the viewer (G-01, G-02), tested in a real browser.

The viewer says what the data on screen is from the way it was loaded, never from a field of the
report: structural validity and financial consistency do not establish where a report came from
(docs/viewer-acceptance.md §8).
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from helpers import DEMO, import_file, open_viewer, other_date, write

ID = {
    "en": {
        "demo": "Synthetic demonstration data",
        "local": "Local report — source authenticity not independently verified",
    },
    "fr": {
        "demo": "Données de démonstration fictives",
        "local": "Rapport local — authenticité de la source non vérifiée indépendamment",
    },
}
# Words that would present a local report as demonstration data, in either language.
SYNTHETIC_WORDS = ("Synthetic", "synthetic", "Demo", "demonstration", "fictives", "démonstration", "Démo")
VIEWS = ("overview", "exceptions", "queue", "benchmark", "audit")


def banner(page: Any) -> str:
    return str(page.locator("#banner").inner_text())


def identity(page: Any, lang: str = "en") -> str | None:
    """Which identification the banner carries: 'demo', 'local', or None when it names no source."""
    text = banner(page)
    found = [k for k, v in ID[lang].items() if text.startswith(v + " · ")]
    assert len(found) <= 1, text
    return found[0] if found else None


def wait_local(page: Any) -> None:
    """Wait for an accepted local import (a text selector: the page CSP forbids string evaluation)."""
    page.wait_for_selector("#banner:has-text('Local report')")


def switch_lang(page: Any, lang: str) -> None:
    page.click(f"[data-lang={lang}]")


# ---------------------------------------------------------------------------------------------- G-01
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g01_every_view_renders_its_titles_as_text(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    for view in VIEWS:
        page.click(f"[data-view={view}]")
        assert "[object Object]" not in page.locator("body").inner_text(), (lang, view)
    titles = page.locator(".card-t").all_inner_texts()
    assert ("Limites connues" if lang == "fr" else "Known limits") in titles, titles


# ---------------------------------------------------------------------------------------------- G-02
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g02_demo_is_identified_as_synthetic_demonstration_data(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    assert identity(page, lang) == "demo", banner(page)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g02_a_local_import_is_never_called_synthetic(page: Any, base_url: str, tmp_path: Path, lang: str) -> None:
    open_viewer(page, base_url, lang)
    import_file(page, write(tmp_path, "run.json", other_date(DEMO, "2026-10-31")))
    page.wait_for_selector("#run-title:has-text('10')")
    assert identity(page, lang) == "local", banner(page)
    assert not any(w in banner(page) for w in SYNTHETIC_WORDS), banner(page)
    assert not page.errors, page.errors


def test_g02_a_byte_identical_copy_of_the_demo_is_still_a_local_report(page: Any, base_url: str) -> None:
    """Same bytes, same fingerprints, same consistency: the loading path alone says what it is."""
    open_viewer(page, base_url)
    from tools.serve_ui import UI  # noqa: PLC0415

    import_file(page, UI / "sample_run.json")
    wait_local(page)
    assert identity(page) == "local"


CLAIMS = ["Synthetic Demo Data", "Verified bank export · audited", "Données de démonstration fictives"]


@pytest.mark.parametrize("claim", CLAIMS)
def test_g02_the_report_cannot_declare_its_own_identity(page: Any, base_url: str, tmp_path: Path, claim: str) -> None:
    open_viewer(page, base_url)
    doc = other_date(DEMO, "2026-10-31")
    doc["banner"] = claim
    import_file(page, write(tmp_path, "claim.json", doc))
    wait_local(page)
    assert identity(page) == "local"
    for view in VIEWS:
        page.click(f"[data-view={view}]")
        assert claim not in page.locator("body").inner_text(), view


def test_g02_identification_follows_the_language_switch(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "run.json", other_date(DEMO, "2026-10-31")))
    wait_local(page)
    switch_lang(page, "fr")
    assert identity(page, "fr") == "local", banner(page)
    switch_lang(page, "en")
    assert identity(page, "en") == "local", banner(page)


def test_g02_a_refused_import_keeps_the_identification_of_the_active_report(
    page: Any, base_url: str, tmp_path: Path
) -> None:
    open_viewer(page, base_url)
    bad = copy.deepcopy(DEMO)
    del bad["findings"][0]["amount_at_risk_reporting_eur"]
    import_file(page, write(tmp_path, "bad.json", bad))
    page.wait_for_selector("[role=alert]")
    assert identity(page) == "demo", banner(page)  # the demo is still on screen

    import_file(page, write(tmp_path, "ok.json", other_date(DEMO, "2026-10-31")))
    wait_local(page)
    import_file(page, write(tmp_path, "bad2.json", bad))
    page.wait_for_selector("[role=alert]")
    assert identity(page) == "local", banner(page)  # the local report is still on screen


def test_g02_clear_session_removes_the_identification(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "run.json", other_date(DEMO, "2026-10-31")))
    wait_local(page)
    page.click("#purge-btn")
    assert identity(page) is None, banner(page)
    assert not any(w in banner(page) for w in SYNTHETIC_WORDS), banner(page)
    page.click("#demo-btn")
    page.wait_for_selector(".decide")
    assert identity(page) == "demo", banner(page)


def test_g02_reload_after_a_local_import_shows_the_demo_as_demo(page: Any, base_url: str, tmp_path: Path) -> None:
    """The local report lives in memory only; a reload brings back the demo, identified as such."""
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "run.json", other_date(DEMO, "2026-10-31")))
    wait_local(page)
    page.reload()
    page.wait_for_selector(".decide")
    assert identity(page) == "demo", banner(page)


def test_g02_a_failed_draw_restores_the_previous_identification(page: Any, base_url: str, tmp_path: Path) -> None:
    page.add_init_script(
        """(() => {
        const real = Element.prototype.replaceChildren;
        window.__breakNextDraw = false;
        Element.prototype.replaceChildren = function (...nodes) {
          if (window.__breakNextDraw && this.id === 'main') {
            window.__breakNextDraw = false;
            throw new Error('draw failed');
          }
          return real.apply(this, nodes);
        };
    })()"""
    )
    open_viewer(page, base_url)
    page.evaluate("window.__breakNextDraw = true")
    import_file(page, write(tmp_path, "ok.json", other_date(DEMO, "2026-10-31")))
    page.wait_for_selector("[role=alert]")
    assert identity(page) == "demo", banner(page)


def test_g02_the_page_head_tag_agrees_with_the_banner(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "run.json", other_date(DEMO, "2026-10-31")))
    wait_local(page)
    for view in VIEWS:
        page.click(f"[data-view={view}]")
        meta = page.locator(".meta").first.inner_text()
        assert "Local file" in meta, (view, meta)
        assert "Synthetic" not in meta, (view, meta)
