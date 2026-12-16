"""G01-P03 reference patterns adapted to the viewer, tested in a real browser.

Register (triage list and detail, amount breakdown, evidence lineage), billing support queue
(segments, search, total) and the session log in Audit. Every figure shown must be the engine's own text,
or an exact cents sum of it; nothing here sets a status or persists anything.
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from helpers import DEMO, import_file, open_viewer, write

QUEUE_RULES = ("R4_FAILED_PAYMENT_DUNNING", "R5_INVOICE_CASH_GAP")


def to_register(page: Any) -> None:
    page.click("[data-view=exceptions]")
    page.wait_for_selector(".reg-d .det-h")


def test_register_row_shows_the_engine_eur_amount(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    to_register(page)
    first = page.locator(".ri").first
    top = max(DEMO["findings"], key=lambda f: Decimal(f["amount_at_risk_reporting_eur"]))
    amount = first.locator(".amt").inner_text().replace(",", "")
    assert top["amount_at_risk_reporting_eur"] in amount, amount
    assert not page.errors


def test_register_home_end_and_position(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    to_register(page)
    n = len(DEMO["findings"])
    assert page.locator(".det-h .pos").inner_text() == f"Finding 1 of {n}"
    page.locator(".ri").first.focus()  # F3 G-08: the keys act only from inside the list
    page.keyboard.press("End")
    assert page.locator(".det-h .pos").inner_text() == f"Finding {n} of {n}"
    assert page.evaluate("document.activeElement.getAttribute('aria-selected')") == "true"
    page.keyboard.press("Home")
    assert page.locator(".det-h .pos").inner_text() == f"Finding 1 of {n}"


def test_evidence_chain_carries_the_input_fingerprint(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    to_register(page)
    fps = page.locator(".link .fp")
    assert fps.count() >= 1
    full = fps.first.get_attribute("title")
    assert full in DEMO["audit_trail"]["inputs"].values()
    assert full[:12] in fps.first.inner_text()


def test_compared_values_follow_the_language_without_changing(page: Any, base_url: str) -> None:
    open_viewer(page, base_url, lang="fr")
    to_register(page)
    text = page.locator(".cmp").inner_text()
    assert "2026-" not in text, "an ISO date was not shown day first in French"
    assert not page.errors


def test_viewer_offers_no_export_of_its_own(page: Any, base_url: str) -> None:
    """Reporting contracts belong to engineering; the engine's --export-csv is the only CSV export."""
    open_viewer(page, base_url)
    to_register(page)
    assert page.get_by_role("button", name="Export CSV").count() == 0
    assert page.locator("a[download]").count() == 0


def test_queue_segments_and_counts_without_a_total_of_its_own(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    page.click("[data-view=queue]")
    page.wait_for_selector(".qseg")
    items = [f for f in DEMO["findings"] if f["rule_id"] in QUEUE_RULES]
    seg = page.locator(".qseg button")
    assert seg.nth(0).locator(".count").inner_text() == str(len(items))
    # The queue spans several exposures; it shows a count per exposure and no amount the engine did not write:
    # neither a sum across exposures (G-06) nor a sum within one (traceability: every figure is the report's text).
    per_exp: dict[str, list[Decimal]] = {}
    for f in items:
        per_exp.setdefault(f["exposure"], []).append(Decimal(f["amount_at_risk_reporting_eur"]))
    assert len(per_exp) > 1, "the demo queue should span several exposures"
    bar = page.locator(".qbar").inner_text()
    for vals in per_exp.values():
        assert f"· {len(vals)}" in bar, (len(vals), bar)
        if len(vals) > 1:
            assert f"{sum(vals):,.2f}" not in bar, "the viewer added amounts within an exposure"
    total = sum(v for vals in per_exp.values() for v in vals)
    assert f"{total:,.2f}" not in page.locator("main").inner_text(), "the queue adds exposures into one total"
    r4 = [f for f in items if f["rule_id"] == QUEUE_RULES[0]]
    seg.nth(1).click()
    assert page.locator(".ticket").count() == len(r4)
    assert seg.nth(1).get_attribute("aria-pressed") == "true"
    page.fill(".qbar .search input", "no account has this name")
    assert page.locator(".ticket").count() == 0
    assert page.locator(".qtotal").inner_text().strip() == "0 tickets"


def test_queue_exposure_link_leads_to_the_engine_total(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    page.click("[data-view=queue]")
    page.locator(".qexp button").first.click()
    page.wait_for_selector(".tiles.wide")
    e = page.evaluate("location.hash").split("/")[2]
    assert DEMO["summary"]["at_risk_eur_by_exposure"][e].split(".")[0][-3:] in page.locator(".tiles.wide").inner_text()


def first_in(page: Any, base_url: str, ccy: str, lang: str = "en") -> dict[str, Any]:
    page.goto(f"{base_url}?lang={lang}#/exceptions?currency={ccy}")
    page.wait_for_selector(".reg-d .det-h")
    shown = [f for f in DEMO["findings"] if f["currency"] == ccy]
    return max(shown, key=lambda f: Decimal(f["amount_at_risk_reporting_eur"]))


def test_eur_figure_states_the_engine_closing_rate_and_its_source(page: Any, base_url: str) -> None:
    rates = DEMO["kpis"]["fx_closing_rates"]
    for ccy, rate in rates.items():
        f = first_in(page, base_url, ccy)
        tile = page.locator(".reg-d .tiles .tile").nth(1).inner_text()
        assert f"1 EUR = {rate} {ccy}" in tile, tile
        assert DEMO["kpis"]["fx_closing_date"] in tile
        chain = page.locator(".reg-d .chain").inner_text()
        assert "fx_rates.csv" in chain, chain
        assert DEMO["audit_trail"]["inputs"]["fx_rates.csv"][:12] in chain, "the rate does not cite fx_rates.csv"
        # The rate shown is the one the engine used: its own amount over that rate gives its own EUR figure.
        eur = (Decimal(f["amount_at_risk"]) / Decimal(rate)).quantize(Decimal("0.01"), ROUND_HALF_UP)
        assert str(eur) == f["amount_at_risk_reporting_eur"], (f["entity_id"], eur)
    first_in(page, base_url, "EUR")
    assert "Already in EUR" in page.locator(".reg-d .tiles .tile").nth(1).inner_text()
    assert not page.errors


def test_rate_in_french_keeps_every_digit(page: Any, base_url: str) -> None:
    ccy, rate = next(iter(DEMO["kpis"]["fx_closing_rates"].items()))
    first_in(page, base_url, ccy, lang="fr")
    tile = page.locator(".reg-d .tiles .tile").nth(1).inner_text()
    assert f"1 EUR = {rate.replace('.', ',')} {ccy}" in tile, tile


def test_missing_or_misdated_rate_is_stated_never_derived(page: Any, base_url: str, tmp_path: Path) -> None:
    ccy = next(iter(DEMO["kpis"]["fx_closing_rates"]))
    for change in ("drop", "date"):
        doc = copy.deepcopy(DEMO)
        if change == "drop":
            del doc["kpis"]["fx_closing_rates"][ccy]
        else:
            doc["kpis"]["fx_closing_date"] = "2026-10-31"
        open_viewer(page, base_url)
        import_file(page, write(tmp_path, f"{change}.json", doc))
        page.wait_for_function("() => document.body.innerText.includes('Local report')")
        page.evaluate(f"location.hash = '#/exceptions?currency={ccy}'")
        page.wait_for_selector(".reg-d .det-h")
        tile = page.locator(".reg-d .tiles .tile").nth(1).inner_text()
        assert f"the report states no closing rate for {ccy}" in tile, (change, tile)
        assert not re.search(r"1 EUR = [\d.]+", tile), (change, tile)


def test_exposure_by_currency_shows_each_closing_rate(page: Any, base_url: str) -> None:
    e = next(k for k, v in DEMO["summary"]["at_risk_eur_by_exposure"].items() if v not in ("0", "0.00"))
    page.goto(f"{base_url}#/exposure/{e}")
    page.wait_for_selector(".tiles.wide")
    body = page.locator("main").inner_text()
    for ccy, rate in DEMO["kpis"]["fx_closing_rates"].items():
        assert rate in body, (ccy, rate)


def test_no_unauthorised_accent_in_the_new_patterns(page: Any, base_url: str, tmp_path: Path) -> None:
    """Design system: the attention pill is the one accent; risk colours mark severity and amounts only."""
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "bad.json", "{"))
    page.wait_for_selector("[role=alert]")
    page.click("[data-view=audit]")
    crit = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--crit').trim()")
    colours = page.evaluate(
        "[...document.querySelectorAll('.events *, .qbar *')].map((n) => getComputedStyle(n).color)"
    )
    page.click("[data-view=queue]")
    colours += page.evaluate("[...document.querySelectorAll('.qbar *')].map((n) => getComputedStyle(n).color)")
    probe = page.evaluate(
        "(c) => { const d = document.createElement('i'); d.style.color = c; document.body.append(d);"
        " const v = getComputedStyle(d).color; d.remove(); return v; }",
        crit,
    )
    assert probe not in colours, "a new pattern uses the risk colour as decoration"


def test_session_log_records_refusal_and_clear_in_french(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url, lang="fr")
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    page.set_input_files("#file-input", str(bad))
    page.wait_for_selector("[role=alert]")
    page.click("[data-view=audit]")
    log = page.locator(".events").inner_text()
    assert "Rapport refusé" in log, log
    assert "Rapport de démo ouvert" in log, log
    page.fill(".events-c .search input", "refusé")
    assert page.locator(".ev").count() == 1
    assert not page.errors


def test_no_horizontal_scroll_at_390(browser: Any, base_url: str) -> None:
    context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page = context.new_page()
    open_viewer(page, base_url)
    for view in ("exceptions", "queue", "audit"):
        page.click(f"[data-view={view}]")
        page.wait_for_timeout(100)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), view
    context.close()
